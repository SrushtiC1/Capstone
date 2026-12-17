from __future__ import annotations

from datetime import date
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload

from app.config import get_settings
from app.database import get_db
from app.models import ReplyDraft, WhatsAppMessage, utcnow_naive
from app.schemas import (
    ImportMessagesTextRequest,
    ManualReviewResolveRequest,
    ProcessMessagesRequest,
    ProcessMessagesResponse,
    WhatsAppMessageOut,
)
from app.services.analytics_service import serialize_message
from app.services.business_rules import BusinessRuleError
from app.services.message_processor import MessageProcessorService, parse_bulk_whatsapp_text
from app.services.order_service import create_order_with_rules
from app.services.reply_generator import create_or_update_reply_draft, generate_reply_text

router = APIRouter(prefix="/api/messages", tags=["Messages"])


@router.get("", response_model=List[WhatsAppMessageOut])
def list_messages(
    status: Optional[str] = Query(None),
    customer: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    query = db.query(WhatsAppMessage).options(joinedload(WhatsAppMessage.linked_order))
    if status:
        query = query.filter(WhatsAppMessage.processing_status == status)
    if customer:
        query = query.filter(WhatsAppMessage.customer_name.ilike(f"%{customer}%"))
    rows = query.order_by(WhatsAppMessage.message_timestamp.desc(), WhatsAppMessage.id.desc()).all()
    return [serialize_message(r) for r in rows]


@router.post("/process", response_model=ProcessMessagesResponse)
def process_messages(payload: ProcessMessagesRequest, db: Session = Depends(get_db)):
    processor = MessageProcessorService()
    batch = [
        {
            "message_id": m.message_id,
            "customer_name": m.customer_name,
            "timestamp": m.timestamp,
            "text": m.text,
        }
        for m in payload.messages
    ]
    processed = processor.process_batch(db, batch, auto_commit=payload.auto_commit)
    db.commit()
    # Reload with relationships
    ids = [m.id for m in processed]
    rows = (
        db.query(WhatsAppMessage)
        .options(joinedload(WhatsAppMessage.linked_order))
        .filter(WhatsAppMessage.id.in_(ids))
        .order_by(WhatsAppMessage.message_timestamp.asc())
        .all()
    )
    return ProcessMessagesResponse(
        processed_count=len(rows),
        results=[serialize_message(r) for r in rows],
    )


@router.post("/import", response_model=ProcessMessagesResponse)
def import_raw_messages(payload: ImportMessagesTextRequest, db: Session = Depends(get_db)):
    settings = get_settings()
    default_d = payload.default_date or date.fromisoformat(settings.business_date)
    parsed = parse_bulk_whatsapp_text(payload.raw_text, default_date=default_d)
    if not parsed:
        raise HTTPException(
            status_code=400,
            detail=(
                "Could not parse any WhatsApp messages. Expected format like "
                "'09:15 Rohit: need half kg red velvet eggless'."
            ),
        )
    processor = MessageProcessorService()
    processed = processor.process_batch(db, parsed, auto_commit=payload.auto_commit)
    db.commit()
    ids = [m.id for m in processed]
    rows = (
        db.query(WhatsAppMessage)
        .options(joinedload(WhatsAppMessage.linked_order))
        .filter(WhatsAppMessage.id.in_(ids))
        .order_by(WhatsAppMessage.message_timestamp.asc())
        .all()
    )
    return ProcessMessagesResponse(
        processed_count=len(rows),
        results=[serialize_message(r) for r in rows],
    )


@router.post("/{message_id}/resolve", response_model=WhatsAppMessageOut)
def resolve_uncertain_message(
    message_id: int,
    payload: ManualReviewResolveRequest,
    db: Session = Depends(get_db),
):
    """Editable review screen endpoint: commit a manually corrected/clarified order from a message."""
    msg = db.query(WhatsAppMessage).filter(WhatsAppMessage.id == message_id).first()
    if not msg:
        raise HTTPException(status_code=404, detail="Message not found.")

    raw_items = [
        {
            "product_name": i.product_name,
            "quantity": i.quantity,
            "eggless": i.eggless,
        }
        for i in payload.items
    ]
    try:
        order = create_order_with_rules(
            db=db,
            customer_name=payload.customer_name or msg.customer_name,
            raw_items=raw_items,
            order_date=msg.message_timestamp,
            fulfillment_date=payload.fulfillment_date,
            fulfillment_time=payload.fulfillment_time,
            fulfillment_type=payload.fulfillment_type,
            delivery_address=payload.delivery_address,
            notes=payload.notes,
            source_message_id=msg.id,
        )
    except BusinessRuleError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    msg.linked_order_id = order.id
    msg.processing_status = "rejected" if order.status == "Rejected" else "processed"
    msg.requires_confirmation = False
    msg.reviewed_by_user = True
    msg.ai_explanation = f"Manually reviewed & committed as order {order.order_code} (₹{order.final_amount})."
    msg.updated_at = utcnow_naive()

    # Mark any pending clarification draft on this message as resolved/updated
    pending_draft = (
        db.query(ReplyDraft)
        .filter(ReplyDraft.message_id == msg.id, ReplyDraft.status == "pending")
        .first()
    )
    scenario = "same_day_rejection" if order.status == "Rejected" else "order_confirmation"
    create_or_update_reply_draft(
        db=db,
        customer_id=order.customer_id,
        customer_name=order.customer.name,
        order_id=order.id,
        message_id=msg.id,
        scenario=scenario,
        reason="Order reviewed and confirmed by Meera.",
        original_message=msg.original_text,
        suggested_reply=generate_reply_text(scenario, order.customer.name, order),
    )
    if pending_draft and pending_draft.order_id is None:
        pending_draft.status = "dismissed"

    db.commit()
    db.refresh(msg)
    return serialize_message(msg)
