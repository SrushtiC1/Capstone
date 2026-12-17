from __future__ import annotations

import hashlib
import json
import re
from datetime import date, datetime, time
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy.orm import Session

from app.models import Customer, Order, OrderEvent, ReplyDraft, WhatsAppMessage, utcnow_naive
from app.services.ai_extractor import AIExtractorService, ExtractionResult
from app.services.business_rules import BusinessRuleError, normalize_product_name
from app.services.order_service import (
    ACTIVE_ORDER_STATUSES,
    cancel_order,
    create_order_with_rules,
    get_or_create_customer,
    log_order_event,
    record_payment,
    update_order_details,
)
from app.services.reply_generator import create_or_update_reply_draft, generate_reply_text


def _normalize_text_fingerprint(customer_name: str, text: str) -> str:
    norm_customer = " ".join(customer_name.strip().lower().split())
    norm_text = re.sub(r"\s+", " ", text.strip().lower())
    payload = f"{norm_customer}::{norm_text}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:32]


def _default_external_id(customer_name: str, timestamp: datetime, text: str) -> str:
    payload = f"{customer_name.strip().lower()}::{timestamp.isoformat()}::{text.strip()}"
    return "msg_" + hashlib.sha256(payload.encode("utf-8")).hexdigest()[:20]


def parse_bulk_whatsapp_text(raw_text: str, default_date: Optional[date] = None) -> List[Dict[str, Any]]:
    """
    Parse pasted WhatsApp message blocks such as:
      09:02 Anjali:
      "Hi Meera, 1 kg chocolate truffle for tomorrow evening, pickup. Thanks!"
    or single-line with timestamp:
      16:10 Kavya: Paid 1000 advance on GPay
    or single-line without timestamp (e.g. evening batch):
      Rohit: Please change my cupcakes from 12 to 18.
      New customer: 1 kg chocolate truffle for Sunday pickup.
    """
    base_date = default_date or date(2026, 12, 16)
    lines = [ln.rstrip() for ln in raw_text.splitlines()]
    parsed: List[Dict[str, Any]] = []

    ts_header_re = re.compile(
        r"^(?:[-*]\s*)?(?:\[?(\d{4}-\d{2}-\d{2})[,\s]+)?(\d{1,2}:\d{2})(?:\s*(am|pm))?\]?(?:\s*[-–—]\s*|\s+)([A-Za-z][A-Za-z\s]{0,40}?):\s*(.*)$",
        re.IGNORECASE,
    )
    plain_header_re = re.compile(
        r"^(?:[-*]\s*)?\"?([A-Za-z][A-Za-z0-9\s]{0,40}?):\s*(.+?)\"?$",
        re.IGNORECASE,
    )

    current_header: Optional[Dict[str, Any]] = None
    buffer_lines: List[str] = []
    auto_minute_offset = 0

    def flush_current():
        if current_header is None:
            return
        msg_body = " ".join(buffer_lines).strip()
        if msg_body.startswith('"') and msg_body.endswith('"') and len(msg_body) >= 2:
            msg_body = msg_body[1:-1].strip()
        if msg_body:
            current_header["text"] = msg_body
            parsed.append(current_header)

    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        m_ts = ts_header_re.match(stripped)
        if m_ts:
            flush_current()
            buffer_lines = []
            date_part, time_part, ampm, sender, inline_text = m_ts.groups()
            d = date.fromisoformat(date_part) if date_part else base_date
            hh, mm = map(int, time_part.split(":"))
            if ampm:
                if ampm.lower() == "pm" and hh < 12:
                    hh += 12
                elif ampm.lower() == "am" and hh == 12:
                    hh = 0
            ts = datetime.combine(d, time(hh, mm))
            current_header = {
                "customer_name": sender.strip(),
                "timestamp": ts,
                "text": "",
            }
            if inline_text.strip():
                buffer_lines.append(inline_text.strip())
            continue

        # Check plain "Customer Name: message" when not inside a multi-line body or when line looks like sender: message
        m_plain = plain_header_re.match(stripped)
        if m_plain and (current_header is None or not stripped.startswith('"')):
            flush_current()
            buffer_lines = []
            sender, inline_text = m_plain.groups()
            # Default evening batch timestamps starting at 18:00 incrementing by 1 min
            hh = 18 + (auto_minute_offset // 60)
            mm = auto_minute_offset % 60
            auto_minute_offset += 1
            ts = datetime.combine(base_date, time(min(hh, 23), mm))
            current_header = {
                "customer_name": sender.strip(),
                "timestamp": ts,
                "text": "",
            }
            if inline_text.strip():
                buffer_lines.append(inline_text.strip())
            continue

        if current_header is not None:
            buffer_lines.append(stripped)

    flush_current()
    return parsed


class MessageProcessorService:
    """
    12-step WhatsApp Message Processing Pipeline:
      1. Identify customer
      2. Extract products
      3. Extract quantities
      4. Identify variants (eggless)
      5. Extract delivery/pickup preference
      6. Understand delivery dates/times
      7. Identify modifications & cancellations
      8. Identify payment info
      9. Detect duplicate messages
      10. Validate against business rules
      11. Create or update order
      12. Store AI explanation & generate reply draft if needed
    """

    def __init__(self) -> None:
        self.extractor = AIExtractorService()

    def process_batch(
        self,
        db: Session,
        messages: List[Dict[str, Any]],
        auto_commit: bool = True,
    ) -> List[WhatsAppMessage]:
        # Process strictly chronologically!
        ordered = sorted(messages, key=lambda m: m["timestamp"])
        results: List[WhatsAppMessage] = []
        for raw in ordered:
            msg_record = self.process_single_message(
                db=db,
                customer_name=raw["customer_name"],
                timestamp=raw["timestamp"],
                text=raw["text"],
                external_message_id=raw.get("message_id"),
                auto_commit=auto_commit,
            )
            results.append(msg_record)
        return results

    def process_single_message(
        self,
        db: Session,
        customer_name: str,
        timestamp: datetime,
        text: str,
        external_message_id: Optional[str] = None,
        auto_commit: bool = True,
    ) -> WhatsAppMessage:
        msg_row, _ = self.process_single_message_with_outcome(
            db=db,
            customer_name=customer_name,
            timestamp=timestamp,
            text=text,
            external_message_id=external_message_id,
            auto_commit=auto_commit,
        )
        return msg_row

    def process_single_message_with_outcome(
        self,
        db: Session,
        customer_name: str,
        timestamp: datetime,
        text: str,
        external_message_id: Optional[str] = None,
        auto_commit: bool = True,
    ) -> Tuple[WhatsAppMessage, Dict[str, Any]]:
        ext_id = external_message_id or _default_external_id(customer_name, timestamp, text)
        clean_name = " ".join(customer_name.strip().split())
        fingerprint = _normalize_text_fingerprint(clean_name, text)

        # Idempotency check 1: Exact external_message_id match
        existing_by_id = (
            db.query(WhatsAppMessage)
            .filter(WhatsAppMessage.external_message_id == ext_id)
            .first()
        )
        if existing_by_id:
            return existing_by_id, {
                "is_new": False,
                "action_taken": "duplicate_skipped",
                "order_code": existing_by_id.linked_order.order_code if existing_by_id.linked_order else None,
                "affected_date": (
                    existing_by_id.linked_order.fulfillment_date.isoformat()
                    if existing_by_id.linked_order and existing_by_id.linked_order.fulfillment_date
                    else None
                ),
                "detail": f"Already processed (message ID {ext_id}); skipped safely.",
            }

        # Idempotency check 2: Exact same (customer + normalized text + timestamp) even without matching external_id
        existing_exact = (
            db.query(WhatsAppMessage)
            .filter(
                WhatsAppMessage.content_fingerprint == fingerprint,
                WhatsAppMessage.message_timestamp == timestamp,
            )
            .first()
        )
        if existing_exact:
            return existing_exact, {
                "is_new": False,
                "action_taken": "duplicate_skipped",
                "order_code": existing_exact.linked_order.order_code if existing_exact.linked_order else None,
                "affected_date": (
                    existing_exact.linked_order.fulfillment_date.isoformat()
                    if existing_exact.linked_order and existing_exact.linked_order.fulfillment_date
                    else None
                ),
                "detail": f"Exact duplicate at {timestamp.strftime('%H:%M')} already processed; skipped safely.",
            }

        customer = get_or_create_customer(db, clean_name)

        # Step 9 (early check): Duplicate message content from the same customer at a different timestamp
        duplicate_source = (
            db.query(WhatsAppMessage)
            .filter(
                WhatsAppMessage.content_fingerprint == fingerprint,
                WhatsAppMessage.processing_status != "duplicate_merged",
            )
            .order_by(WhatsAppMessage.message_timestamp.asc())
            .first()
        )

        # Run AI / deterministic extraction
        extraction: ExtractionResult = self.extractor.extract(
            customer_name=clean_name,
            text=text,
            message_timestamp=timestamp,
        )

        msg_row = WhatsAppMessage(
            external_message_id=ext_id,
            content_fingerprint=fingerprint,
            customer_id=customer.id,
            customer_name=customer.name,
            message_timestamp=timestamp,
            original_text=text.strip(),
            intent=extraction.intent,
            extracted_json=json.dumps(extraction.to_dict()),
            ai_explanation=extraction.explanation,
            ai_provider=extraction.provider,
            confidence=extraction.confidence,
            requires_confirmation=extraction.requires_confirmation,
            processing_status="processed",
        )
        db.add(msg_row)
        db.flush()

        # Handle duplicate content merge
        if duplicate_source is not None:
            msg_row.intent = "duplicate"
            msg_row.processing_status = "duplicate_merged"
            msg_row.duplicate_of_message_id = duplicate_source.id
            msg_row.linked_order_id = duplicate_source.linked_order_id
            msg_row.requires_confirmation = False
            msg_row.ai_explanation = (
                f"Detected duplicate of message #{duplicate_source.id} sent at "
                f"{duplicate_source.message_timestamp.strftime('%H:%M')}. "
                f"Merged into existing order without creating a duplicate."
            )
            linked_code = None
            affected_d = None
            if duplicate_source.linked_order_id:
                linked_order = db.get(Order, duplicate_source.linked_order_id)
                if linked_order:
                    linked_code = linked_order.order_code
                    affected_d = linked_order.fulfillment_date.isoformat() if linked_order.fulfillment_date else None
                    log_order_event(
                        db,
                        event_type="duplicate_merged",
                        description=(
                            f"Duplicate message #{msg_row.id} from {customer.name} merged "
                            f"into existing order {linked_order.order_code}."
                        ),
                        order_id=linked_order.id,
                        message_id=msg_row.id,
                    )
                    create_or_update_reply_draft(
                        db=db,
                        customer_id=customer.id,
                        customer_name=customer.name,
                        order_id=linked_order.id,
                        message_id=msg_row.id,
                        scenario="duplicate_ack",
                        reason="Duplicate message detected; reassure customer order is recorded once.",
                        original_message=text.strip(),
                        suggested_reply=generate_reply_text("duplicate_ack", customer.name, linked_order),
                    )
            db.flush()
            return msg_row, {
                "is_new": False,
                "action_taken": "duplicate_skipped",
                "order_code": linked_code,
                "affected_date": affected_d,
                "detail": msg_row.ai_explanation,
            }

        # Route by extracted intent
        action_taken = "processed"
        if extraction.intent == "cancel_order":
            self._handle_cancellation(db, msg_row, customer, extraction)
            action_taken = "cancelled" if msg_row.linked_order_id else "needs_review"
        elif extraction.intent == "payment":
            self._handle_payment(db, msg_row, customer, extraction, timestamp)
            action_taken = "payment_recorded" if msg_row.processing_status == "processed" else "needs_review"
        elif extraction.intent == "modify_order":
            self._handle_modification(db, msg_row, customer, extraction, auto_commit)
            action_taken = "updated" if msg_row.linked_order_id else "needs_review"
        elif extraction.intent == "inquiry":
            self._handle_inquiry(db, msg_row, customer, extraction)
            action_taken = "inquiry"
        elif extraction.intent == "clarification_needed":
            self._handle_clarification(db, msg_row, customer, extraction)
            action_taken = "clarification_needed"
        elif extraction.intent == "create_order":
            self._handle_create_order(db, msg_row, customer, extraction, timestamp, auto_commit)
            if msg_row.processing_status == "rejected":
                action_taken = "rejected"
            elif msg_row.processing_status == "needs_review":
                action_taken = "needs_review"
            else:
                action_taken = "created"

        db.flush()
        linked_order = db.get(Order, msg_row.linked_order_id) if msg_row.linked_order_id else None
        return msg_row, {
            "is_new": True,
            "action_taken": action_taken,
            "order_code": linked_order.order_code if linked_order else None,
            "affected_date": (
                linked_order.fulfillment_date.isoformat()
                if linked_order and linked_order.fulfillment_date
                else None
            ),
            "detail": msg_row.ai_explanation,
        }

    def _find_latest_active_order(self, db: Session, customer_id: int) -> Optional[Order]:
        return (
            db.query(Order)
            .filter(
                Order.customer_id == customer_id,
                Order.status.in_(ACTIVE_ORDER_STATUSES),
            )
            .order_by(Order.order_date.desc(), Order.id.desc())
            .first()
        )

    def _handle_cancellation(
        self,
        db: Session,
        msg_row: WhatsAppMessage,
        customer: Customer,
        extraction: ExtractionResult,
    ) -> None:
        order = self._find_latest_active_order(db, customer.id)
        if not order:
            msg_row.processing_status = "needs_review"
            msg_row.requires_confirmation = True
            msg_row.ai_explanation = (
                f"Cancellation requested by {customer.name}, but no active order was found."
            )
            return

        cancel_order(
            db,
            order=order,
            reason=extraction.cancellation_reason or "Cancelled by customer via WhatsApp",
            source_message_id=msg_row.id,
        )
        msg_row.linked_order_id = order.id
        msg_row.processing_status = "processed"
        msg_row.ai_explanation = (
            f"Cancelled order {order.order_code} for {customer.name}; "
            f"revenue and baking capacity updated to ₹0 and 0 kg."
        )
        create_or_update_reply_draft(
            db=db,
            customer_id=customer.id,
            customer_name=customer.name,
            order_id=order.id,
            message_id=msg_row.id,
            scenario="cancellation_confirmation",
            reason="Acknowledge customer's cancellation request.",
            original_message=msg_row.original_text,
            suggested_reply=generate_reply_text("cancellation_confirmation", customer.name, order),
        )

    def _handle_payment(
        self,
        db: Session,
        msg_row: WhatsAppMessage,
        customer: Customer,
        extraction: ExtractionResult,
        timestamp: datetime,
    ) -> None:
        order = self._find_latest_active_order(db, customer.id)
        if not order or not extraction.payment:
            msg_row.processing_status = "needs_review"
            msg_row.requires_confirmation = True
            msg_row.ai_explanation = (
                f"Payment message received from {customer.name}, but matching active order "
                f"or amount could not be resolved automatically."
            )
            return

        if extraction.payment.is_full_payment and extraction.payment.amount <= 0:
            amt = Decimal(str(order.outstanding_amount))
        else:
            amt = Decimal(str(extraction.payment.amount))

        if amt <= Decimal("0.00"):
            msg_row.linked_order_id = order.id
            msg_row.processing_status = "needs_review"
            msg_row.requires_confirmation = True
            msg_row.ai_explanation = (
                f"Payment notification received for {order.order_code}, but outstanding balance is already ₹0.00."
            )
            return

        try:
            record_payment(
                db=db,
                order=order,
                amount=amt,
                payment_method=extraction.payment.method,
                payment_date=timestamp,
                reference_note=f"WhatsApp message #{msg_row.id}: {msg_row.original_text}",
                source_message_id=msg_row.id,
                idempotency_key=f"msg_pay_{msg_row.external_message_id}",
            )
        except BusinessRuleError as exc:
            msg_row.processing_status = "needs_review"
            msg_row.requires_confirmation = True
            msg_row.linked_order_id = order.id
            msg_row.ai_explanation = f"Payment flagged for review: {exc}"
            return

        msg_row.linked_order_id = order.id
        msg_row.processing_status = "processed"
        msg_row.ai_explanation = (
            f"Recorded ₹{amt:.2f} ({extraction.payment.method}) against {order.order_code}. "
            f"Remaining due: ₹{order.outstanding_amount}."
        )
        # Update reply drafts appropriately
        if order.needs_time_confirmation:
            create_or_update_reply_draft(
                db=db,
                customer_id=customer.id,
                customer_name=customer.name,
                order_id=order.id,
                message_id=msg_row.id,
                scenario="time_confirmation",
                reason="Fulfillment time is unspecified for next-day order; confirm time >= 24h notice and acknowledge payment.",
                original_message=msg_row.original_text,
                suggested_reply=generate_reply_text("time_confirmation", customer.name, order),
            )
        elif Decimal(str(order.outstanding_amount)) == Decimal("0.00"):
            create_or_update_reply_draft(
                db=db,
                customer_id=customer.id,
                customer_name=customer.name,
                order_id=order.id,
                message_id=msg_row.id,
                scenario="order_payment_confirmation",
                reason="Confirm updated order and acknowledge receipt of full payment.",
                original_message=msg_row.original_text,
                suggested_reply=generate_reply_text("order_payment_confirmation", customer.name, order),
            )

    def _handle_modification(
        self,
        db: Session,
        msg_row: WhatsAppMessage,
        customer: Customer,
        extraction: ExtractionResult,
        auto_commit: bool,
    ) -> None:
        order = self._find_latest_active_order(db, customer.id)
        if not order:
            msg_row.processing_status = "needs_review"
            msg_row.requires_confirmation = True
            msg_row.ai_explanation = (
                f"Modification requested by {customer.name}, but no active order was found to update."
            )
            return

        # Merge/replace matching items on the original order (preserving order_date & history)
        updated_items: List[Dict[str, Any]] = [
            {
                "product_name": item.product_name,
                "quantity": item.quantity,
                "eggless": item.eggless,
            }
            for item in order.items
        ]
        change_notes: List[str] = []
        for mod_item in extraction.items:
            if mod_item.product == "__EXISTING_CAKE__":
                target = next((x for x in updated_items if "Cake" in x["product_name"]), None)
                if target is None and updated_items:
                    target = updated_items[0]
                if target:
                    old_q = target["quantity"]
                    target["quantity"] = Decimal(str(mod_item.quantity))
                    if mod_item.eggless:
                        target["eggless"] = True
                    change_notes.append(f"{target['product_name']}: {old_q} -> {target['quantity']} kg")
                continue

            if mod_item.product == "__EXISTING_ITEM__":
                if updated_items:
                    target = updated_items[-1]
                    old_q = target["quantity"]
                    target["quantity"] = Decimal(str(mod_item.quantity))
                    change_notes.append(f"{target['product_name']}: {old_q} -> {target['quantity']}")
                continue

            canonical = normalize_product_name(mod_item.product)
            replaced = False
            for existing in updated_items:
                if existing["product_name"] == canonical:
                    old_q = existing["quantity"]
                    existing["quantity"] = Decimal(str(mod_item.quantity))
                    if mod_item.eggless:
                        existing["eggless"] = True
                    change_notes.append(f"{canonical}: {old_q} -> {existing['quantity']}")
                    replaced = True
                    break
            if not replaced:
                updated_items.append(
                    {
                        "product_name": canonical,
                        "quantity": Decimal(str(mod_item.quantity)),
                        "eggless": mod_item.eggless,
                    }
                )
                change_notes.append(f"Added {mod_item.quantity} {canonical}")

        new_date = date.fromisoformat(extraction.delivery_date) if extraction.delivery_date else None
        new_ft = extraction.fulfillment_type if extraction.fulfillment_type != "unspecified" else None

        update_order_details(
            db=db,
            order=order,
            raw_items=updated_items,
            fulfillment_date=new_date,
            fulfillment_time=extraction.delivery_time,
            fulfillment_type=new_ft,
            delivery_address=extraction.address,
            source_message_id=msg_row.id,
        )
        if change_notes:
            log_order_event(
                db,
                event_type="quantity_changed",
                description=f"Order {order.order_code} modified ({'; '.join(change_notes)}). Original timestamp {order.order_date.strftime('%Y-%m-%d %H:%M')} preserved.",
                order_id=order.id,
                message_id=msg_row.id,
                metadata={"changes": change_notes},
            )
        msg_row.linked_order_id = order.id
        msg_row.processing_status = "processed"
        msg_row.requires_confirmation = bool(order.needs_time_confirmation)
        msg_row.ai_explanation = (
            f"Updated existing order {order.order_code} in place ({'; '.join(change_notes) or 'details updated'}). "
            f"Recalculated bill: ₹{order.final_amount}."
            + (" Fulfillment time still pending confirmation." if order.needs_time_confirmation else "")
        )
        if order.needs_time_confirmation:
            ack_note = (
                f"I've updated your order ({order.order_code}) to "
                f"{'; '.join(change_notes) or 'the new quantity'} (Revised total: ₹{int(order.final_amount):,})."
            )
            create_or_update_reply_draft(
                db=db,
                customer_id=customer.id,
                customer_name=customer.name,
                order_id=order.id,
                message_id=msg_row.id,
                scenario="time_confirmation",
                reason="Order updated; still requires fulfillment time confirmation for 24-hour notice rule.",
                original_message=msg_row.original_text,
                suggested_reply=generate_reply_text("time_confirmation", customer.name, order, extra_note=ack_note),
            )
        else:
            create_or_update_reply_draft(
                db=db,
                customer_id=customer.id,
                customer_name=customer.name,
                order_id=order.id,
                message_id=msg_row.id,
                scenario="order_modification_confirmation",
                reason="Acknowledge updated item quantity and confirm revised total.",
                original_message=msg_row.original_text,
                suggested_reply=generate_reply_text("order_modification_confirmation", customer.name, order),
            )

    def _handle_inquiry(
        self,
        db: Session,
        msg_row: WhatsAppMessage,
        customer: Customer,
        extraction: ExtractionResult,
    ) -> None:
        msg_row.processing_status = "ignored_inquiry"
        msg_row.requires_confirmation = False
        scenario = (
            "gluten_free_inquiry"
            if extraction.inquiry_topic == "gluten_free"
            else "missing_information"
        )
        reason = (
            "Gluten-free inquiry only; do not treat as an order and do not promise availability."
            if scenario == "gluten_free_inquiry"
            else "General inquiry; reply needed."
        )
        create_or_update_reply_draft(
            db=db,
            customer_id=customer.id,
            customer_name=customer.name,
            order_id=None,
            message_id=msg_row.id,
            scenario=scenario,
            reason=reason,
            original_message=msg_row.original_text,
            suggested_reply=generate_reply_text(scenario, customer.name),
        )

    def _handle_clarification(
        self,
        db: Session,
        msg_row: WhatsAppMessage,
        customer: Customer,
        extraction: ExtractionResult,
    ) -> None:
        # Check if customer actually has a historical delivered/confirmed order
        prior_order = (
            db.query(Order)
            .filter(
                Order.customer_id == customer.id,
                Order.status.in_(["Confirmed", "Preparing", "Ready", "Delivered"]),
            )
            .order_by(Order.order_date.desc())
            .first()
        )
        msg_row.processing_status = "pending_clarification"
        msg_row.requires_confirmation = True
        if prior_order:
            msg_row.ai_explanation = (
                f"Customer has a previous order ({prior_order.order_code}), "
                f"but requires baker confirmation before duplicating."
            )
        else:
            msg_row.ai_explanation = (
                f"Cannot resolve 'same as last time' for {customer.name} because no historical "
                f"order data exists. No order or bill invented; clarification reply queued."
            )
        create_or_update_reply_draft(
            db=db,
            customer_id=customer.id,
            customer_name=customer.name,
            order_id=None,
            message_id=msg_row.id,
            scenario="order_clarification",
            reason="Missing item/order details ('same as last time' with no prior order history).",
            original_message=msg_row.original_text,
            suggested_reply=generate_reply_text("order_clarification", customer.name),
        )

    def _handle_create_order(
        self,
        db: Session,
        msg_row: WhatsAppMessage,
        customer: Customer,
        extraction: ExtractionResult,
        timestamp: datetime,
        auto_commit: bool,
    ) -> None:
        raw_items = [
            {
                "product_name": i.product,
                "quantity": Decimal(str(i.quantity)),
                "eggless": i.eggless,
            }
            for i in extraction.items
        ]
        fulfillment_date = (
            date.fromisoformat(extraction.delivery_date) if extraction.delivery_date else None
        )

        # If auto_commit is False and extraction is uncertain, hold in needs_review
        if not auto_commit and extraction.requires_confirmation:
            msg_row.processing_status = "needs_review"
            msg_row.requires_confirmation = True
            return

        try:
            order = create_order_with_rules(
                db=db,
                customer_name=customer.name,
                raw_items=raw_items,
                order_date=timestamp,
                fulfillment_date=fulfillment_date,
                fulfillment_time=extraction.delivery_time,
                fulfillment_type=extraction.fulfillment_type,
                delivery_address=extraction.address,
                source_message_id=msg_row.id,
            )
        except BusinessRuleError as exc:
            msg_row.processing_status = "needs_review"
            msg_row.requires_confirmation = True
            msg_row.ai_explanation = f"Validation flagged for review: {exc}"
            create_or_update_reply_draft(
                db=db,
                customer_id=customer.id,
                customer_name=customer.name,
                order_id=None,
                message_id=msg_row.id,
                scenario="missing_information",
                reason=str(exc),
                original_message=msg_row.original_text,
                suggested_reply=generate_reply_text("missing_information", customer.name, extra_note=str(exc)),
            )
            return

        msg_row.linked_order_id = order.id
        if order.status == "Rejected":
            msg_row.processing_status = "rejected"
            msg_row.requires_confirmation = False
            msg_row.ai_explanation = (
                f"Order {order.order_code} rejected: {order.rejection_reason}"
            )
            create_or_update_reply_draft(
                db=db,
                customer_id=customer.id,
                customer_name=customer.name,
                order_id=order.id,
                message_id=msg_row.id,
                scenario="same_day_rejection",
                reason=order.rejection_reason or "24-hour advance notice violated.",
                original_message=msg_row.original_text,
                suggested_reply=generate_reply_text("same_day_rejection", customer.name, order),
            )
        elif order.needs_time_confirmation:
            msg_row.processing_status = "processed"
            msg_row.requires_confirmation = True
            msg_row.ai_explanation = (
                f"Created provisional order {order.order_code} (₹{order.final_amount}). "
                f"Flagged for time confirmation because next-day time is unspecified."
            )
            create_or_update_reply_draft(
                db=db,
                customer_id=customer.id,
                customer_name=customer.name,
                order_id=order.id,
                message_id=msg_row.id,
                scenario="time_confirmation",
                reason="Exact fulfillment time unspecified for next-day order; confirm >= 24h notice.",
                original_message=msg_row.original_text,
                suggested_reply=generate_reply_text("time_confirmation", customer.name, order),
            )
        elif order.needs_clarification:
            msg_row.processing_status = "needs_review"
            msg_row.requires_confirmation = True
            create_or_update_reply_draft(
                db=db,
                customer_id=customer.id,
                customer_name=customer.name,
                order_id=order.id,
                message_id=msg_row.id,
                scenario="missing_information",
                reason="Missing fulfillment date or delivery/pickup preference.",
                original_message=msg_row.original_text,
                suggested_reply=generate_reply_text("missing_information", customer.name, order),
            )
        else:
            msg_row.processing_status = "processed"
            msg_row.requires_confirmation = False
            msg_row.ai_explanation = (
                f"Created confirmed order {order.order_code} for {customer.name} "
                f"(Total: ₹{order.final_amount}, Cake: {order.total_cake_kg} kg)."
            )
            create_or_update_reply_draft(
                db=db,
                customer_id=customer.id,
                customer_name=customer.name,
                order_id=order.id,
                message_id=msg_row.id,
                scenario="order_confirmation",
                reason="Order confirmed; ready to send confirmation reply.",
                original_message=msg_row.original_text,
                suggested_reply=generate_reply_text("order_confirmation", customer.name, order),
            )
