from __future__ import annotations

from typing import Optional
from sqlalchemy.orm import Session

from app.models import Order, ReplyDraft, utcnow_naive
from app.services.ai_extractor import AIExtractorService


def create_or_update_reply_draft(
    db: Session,
    customer_id: Optional[int],
    customer_name: str,
    order_id: Optional[int],
    message_id: Optional[int],
    scenario: str,
    reason: str,
    original_message: str,
    suggested_reply: str,
) -> ReplyDraft:
    """
    Create a pending reply draft, or supersede/update an existing pending draft
    for the same customer/order so Meera's reply queue stays clean and non-redundant.
    """
    existing: Optional[ReplyDraft] = None
    if order_id is not None:
        existing = (
            db.query(ReplyDraft)
            .filter(ReplyDraft.order_id == order_id, ReplyDraft.status == "pending")
            .order_by(ReplyDraft.id.desc())
            .first()
        )
    elif customer_id is not None:
        existing = (
            db.query(ReplyDraft)
            .filter(
                ReplyDraft.customer_id == customer_id,
                ReplyDraft.order_id.is_(None),
                ReplyDraft.scenario == scenario,
                ReplyDraft.status == "pending",
            )
            .order_by(ReplyDraft.id.desc())
            .first()
        )

    if existing:
        existing.message_id = message_id or existing.message_id
        existing.scenario = scenario
        existing.reason = reason
        existing.original_message = original_message
        existing.suggested_reply = suggested_reply
        existing.updated_at = utcnow_naive()
        db.flush()
        return existing

    draft = ReplyDraft(
        customer_id=customer_id,
        customer_name=customer_name,
        order_id=order_id,
        message_id=message_id,
        scenario=scenario,
        reason=reason,
        original_message=original_message,
        suggested_reply=suggested_reply,
        status="pending",
    )
    db.add(draft)
    db.flush()
    return draft


def _format_order_items(order: Order) -> str:
    return ", ".join(
        f"{int(i.quantity) if i.quantity == int(i.quantity) else i.quantity} "
        f"{'kg ' if i.unit == 'kg' else ''}{i.product_name}"
        f"{' (Eggless)' if i.eggless else ''}"
        for i in order.items
    )


def generate_reply_text(
    scenario: str,
    customer_name: str,
    order: Optional[Order] = None,
    extra_note: str = "",
) -> str:
    """
    Generate short, natural WhatsApp reply drafts tailored to each scenario.
    Uses Gemini if live-configured, automatically falling back to deterministic templates.
    Never claims gluten-free availability or auto-sends messages.
    """
    first_name = customer_name.split()[0]

    if scenario == "order_clarification":
        fallback = (
            f"Hi {first_name}! Lovely to hear from you 😊 Could you please share which items "
            f"and quantities you'd like to order this time, along with your preferred date and "
            f"pickup/delivery preference? I don't have your previous order saved yet."
        )
    elif scenario == "gluten_free_inquiry":
        fallback = (
            f"Hi {first_name}! Thanks for reaching out 😊 Which gluten-free product are you "
            f"interested in? Please let me know the item and date you need it for—I'll check "
            f"ingredient availability and confirm whether we can accommodate it."
        )
    elif scenario == "same_day_rejection":
        fallback = (
            f"Hi {first_name}! Thanks for reaching out. Unfortunately, we require at least "
            f"24 hours' notice for all orders, so we won't be able to accommodate a same-day "
            f"delivery today. We'd be happy to take your order for another available date!"
        )
    elif scenario == "time_confirmation":
        date_str = (
            order.fulfillment_date.strftime("%A, %d %b")
            if order and order.fulfillment_date
            else "Thursday"
        )
        mode_phrase = (
            "what pickup time you'd prefer"
            if order and order.fulfillment_type == "pickup"
            else "what delivery time you need"
        )
        prefix = f"Hi {first_name}! "
        if extra_note:
            prefix += f"{extra_note} "
        elif order is not None:
            items_summary = _format_order_items(order)
            prefix += (
                f"Thanks for your order ({order.order_code}) for {items_summary} on {date_str} "
                f"(Total: ₹{int(order.final_amount):,}). "
            )
        msg = (
            f"{prefix}Since we require 24 hours' advance notice, could you please confirm "
            f"{mode_phrase} on {date_str}?"
        )
        if order and order.paid_amount and order.paid_amount > 0:
            msg += (
                f" Also confirming we've received your ₹{int(order.paid_amount):,} advance—"
                f"outstanding balance is ₹{int(order.outstanding_amount):,}."
            )
        fallback = msg.strip()
    elif scenario == "order_payment_confirmation" and order is not None:
        date_str = order.fulfillment_date.strftime("%A, %d %b") if order.fulfillment_date else ""
        items_summary = _format_order_items(order)
        fallback = (
            f"Hi {first_name}! Confirming your updated order ({order.order_code}) for "
            f"{items_summary} on {date_str} ({order.fulfillment_type}"
            f"{f' to {order.delivery_address}' if order.delivery_address else ''}). "
            f"We've received your full payment of ₹{int(order.paid_amount):,}—balance due is ₹0. Thank you!"
        )
    elif scenario == "order_modification_confirmation" and order is not None:
        date_str = order.fulfillment_date.strftime("%A, %d %b") if order.fulfillment_date else ""
        items_summary = _format_order_items(order)
        fallback = (
            f"Hi {first_name}! No problem at all—I've updated your order ({order.order_code}) to "
            f"{items_summary} for {date_str} ({order.fulfillment_type}"
            f"{f' to {order.delivery_address}' if order.delivery_address else ''}). "
            f"Your revised total is ₹{int(order.final_amount):,}."
        )
    elif scenario == "duplicate_ack" and order is not None:
        date_str = order.fulfillment_date.strftime("%A, %d %b") if order.fulfillment_date else ""
        items_summary = _format_order_items(order)
        fallback = (
            f"Hi {first_name}! Confirming we've got your order ({order.order_code}) for "
            f"{items_summary} scheduled for {date_str} ({order.fulfillment_type}"
            f"{f' to {order.delivery_address}' if order.delivery_address else ''})—"
            f"recorded once (no duplicate created). Total bill is ₹{int(order.final_amount):,} "
            f"with free delivery!"
        )
    elif scenario == "cancellation_confirmation":
        fallback = (
            f"Hi {first_name}, your order"
            f"{f' ({order.order_code})' if order else ''} has been cancelled as requested. "
            f"Hope to bake for you again soon!"
        )
    elif scenario == "missing_information":
        fallback = (
            f"Hi {first_name}! Thanks for your message. Could you please confirm "
            f"{extra_note or 'the missing date and pickup/delivery details'} so I can lock in your order?"
        )
    elif scenario == "payment_reminder" and order is not None:
        fallback = (
            f"Hi {first_name}! Friendly reminder for Order {order.order_code}: "
            f"₹{int(order.outstanding_amount):,} is currently outstanding out of ₹{int(order.final_amount):,}."
        )
    elif scenario == "order_confirmation" and order is not None:
        date_str = order.fulfillment_date.strftime("%A, %d %b") if order.fulfillment_date else ""
        fallback = (
            f"Hi {first_name}! Your order ({order.order_code}) for {date_str} is confirmed. "
            f"Total bill: ₹{int(order.final_amount):,}. Thank you!"
        )
    else:
        fallback = f"Hi {first_name}! Thanks for messaging BakeFlow. Let me confirm the details with you shortly."

    # Optional Gemini polish when Gemini API key is active (never claims unconfirmed gluten-free)
    llm_service = AIExtractorService()
    if llm_service.settings.effective_ai_provider == "gemini":
        llm_prompt = (
            "Write a short, friendly, natural WhatsApp reply (max 2-3 sentences) from solo home baker Meera.\n"
            f"Scenario: {scenario}\n"
            f"Customer: {first_name}\n"
            f"Exact Facts (do NOT alter numbers or promise gluten-free availability): {fallback}\n"
            "Return only the WhatsApp message text."
        )
        llm_text = llm_service.generate_reply_with_llm(llm_prompt)
        if llm_text:
            return llm_text

    return fallback
