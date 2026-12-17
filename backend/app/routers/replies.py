from __future__ import annotations

from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models import ReplyDraft, utcnow_naive
from app.schemas import MarkRepliedRequest, ReplyDraftOut
from app.services.analytics_service import serialize_reply

router = APIRouter(prefix="/api/replies", tags=["Replies"])


@router.get("", response_model=List[ReplyDraftOut])
def list_replies(
    status: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    query = db.query(ReplyDraft).options(joinedload(ReplyDraft.order))
    if status and status.lower() != "all":
        query = query.filter(ReplyDraft.status == status)
    rows = query.order_by(ReplyDraft.status.asc(), ReplyDraft.created_at.desc()).all()
    return [serialize_reply(r) for r in rows]


@router.post("/{reply_id}/mark-replied", response_model=ReplyDraftOut)
def mark_replied(
    reply_id: int,
    payload: Optional[MarkRepliedRequest] = None,
    db: Session = Depends(get_db),
):
    draft = db.query(ReplyDraft).options(joinedload(ReplyDraft.order)).filter(ReplyDraft.id == reply_id).first()
    if not draft:
        raise HTTPException(status_code=404, detail="Reply draft not found.")
    if payload and payload.edited_reply is not None:
        draft.edited_reply = payload.edited_reply
    draft.status = "replied"
    draft.replied_at = utcnow_naive()
    draft.updated_at = utcnow_naive()
    db.commit()
    db.refresh(draft)
    return serialize_reply(draft)


@router.put("/{reply_id}", response_model=ReplyDraftOut)
def update_reply_text(
    reply_id: int,
    payload: MarkRepliedRequest,
    db: Session = Depends(get_db),
):
    draft = db.query(ReplyDraft).options(joinedload(ReplyDraft.order)).filter(ReplyDraft.id == reply_id).first()
    if not draft:
        raise HTTPException(status_code=404, detail="Reply draft not found.")
    if payload.edited_reply is not None:
        draft.edited_reply = payload.edited_reply
    draft.updated_at = utcnow_naive()
    db.commit()
    db.refresh(draft)
    return serialize_reply(draft)
