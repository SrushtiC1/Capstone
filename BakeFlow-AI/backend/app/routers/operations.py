from __future__ import annotations

from datetime import date
from typing import Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.schemas import (
    DailyOperationRunOut,
    DailyOperationsOverviewOut,
    DailyOperationsRunRequest,
)
from app.services.message_processor import parse_bulk_whatsapp_text
from app.services.operations_service import (
    execute_daily_operations_run,
    get_daily_operations_overview,
    parse_uploaded_file_content,
    refresh_business_plan,
    reprocess_existing_messages,
    serialize_operation_run,
)

router = APIRouter(prefix="/api/operations", tags=["Daily Operations"])


@router.get("", response_model=DailyOperationsOverviewOut)
def get_operations_overview(db: Session = Depends(get_db)):
    return get_daily_operations_overview(db)


@router.post("/run", response_model=DailyOperationRunOut)
def run_daily_operations(payload: DailyOperationsRunRequest, db: Session = Depends(get_db)):
    settings = get_settings()
    default_d = payload.default_date or date.fromisoformat(settings.business_date)

    batch = []
    if payload.messages:
        batch = [
            {
                "message_id": m.message_id,
                "customer_name": m.customer_name,
                "timestamp": m.timestamp,
                "text": m.text,
            }
            for m in payload.messages
        ]
    elif payload.raw_text:
        batch = parse_bulk_whatsapp_text(payload.raw_text, default_date=default_d)
    else:
        raise HTTPException(
            status_code=400,
            detail="Provide either 'raw_text' or 'messages' to run Daily Operations.",
        )

    if not batch:
        raise HTTPException(
            status_code=400,
            detail=(
                "No valid WhatsApp messages could be parsed. Format lines like "
                "'18:05 Rohit: Please change my cupcakes from 12 to 18.' or 'Rohit: ...'."
            ),
        )

    run = execute_daily_operations_run(
        db=db,
        messages=batch,
        run_type="import_and_process",
        source_label=payload.source_label,
        auto_commit=payload.auto_commit,
    )
    return serialize_operation_run(run)


@router.post("/upload", response_model=DailyOperationRunOut)
async def upload_messages_file(
    file: UploadFile = File(...),
    default_date: Optional[date] = Form(None),
    source_label: Optional[str] = Form(None),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    default_d = default_date or date.fromisoformat(settings.business_date)
    content = await file.read()
    try:
        batch = parse_uploaded_file_content(file.filename or "messages.txt", content, default_d)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to parse uploaded file: {exc}")

    if not batch:
        raise HTTPException(status_code=400, detail="Uploaded file contained no parseable messages.")

    run = execute_daily_operations_run(
        db=db,
        messages=batch,
        run_type="file_upload",
        source_label=source_label or f"File: {file.filename}",
        auto_commit=True,
    )
    return serialize_operation_run(run)


@router.post("/reprocess", response_model=DailyOperationRunOut)
def reprocess_messages_endpoint(db: Session = Depends(get_db)):
    run = reprocess_existing_messages(db)
    return serialize_operation_run(run)


@router.post("/refresh-plan", response_model=DailyOperationRunOut)
def refresh_business_plan_endpoint(db: Session = Depends(get_db)):
    run = refresh_business_plan(db)
    return serialize_operation_run(run)
