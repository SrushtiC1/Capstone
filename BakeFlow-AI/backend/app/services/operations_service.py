from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any, Dict, List, Optional
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.config import get_settings
from app.models import (
    DailyOperationRun,
    Order,
    WhatsAppMessage,
    utcnow_naive,
)
from app.schemas import (
    BakingDayPlanOut,
    DailyOperationItemSummary,
    DailyOperationRunOut,
    DailyOperationsOverviewOut,
)
from app.services.analytics_service import compute_baking_plan_for_date, compute_billing_summary
from app.services.message_processor import MessageProcessorService, parse_bulk_whatsapp_text
from app.services.order_service import (
    ACTIVE_ORDER_STATUSES,
    refresh_capacity_warnings_for_date,
    update_order_details,
)


def _next_run_code(db: Session) -> str:
    max_id = db.query(func.max(DailyOperationRun.id)).scalar() or 0
    return f"RUN-{max_id + 1:04d}"


def _build_baking_schedule_window(
    db: Session,
    business_date: date,
    affected_dates: List[str],
    days: int = 5,
) -> List[BakingDayPlanOut]:
    """Build baking plan covering business_date..business_date+4 plus any extra affected dates (e.g. Sunday)."""
    target_dates = {business_date + timedelta(days=i) for i in range(days)}
    for d_str in affected_dates:
        try:
            target_dates.add(date.fromisoformat(d_str))
        except ValueError:
            pass
    # Also include any active order fulfillment dates in DB so no scheduled day is ever hidden
    active_dates = (
        db.query(Order.fulfillment_date)
        .filter(Order.status.in_(ACTIVE_ORDER_STATUSES), Order.fulfillment_date.isnot(None))
        .distinct()
        .all()
    )
    for (d_val,) in active_dates:
        if d_val is not None:
            target_dates.add(d_val)

    return [compute_baking_plan_for_date(db, d) for d in sorted(target_dates)]


def serialize_operation_run(run: DailyOperationRun) -> DailyOperationRunOut:
    try:
        affected_dates = json.loads(run.affected_dates_json or "[]")
    except Exception:
        affected_dates = []
    try:
        raw_items = json.loads(run.summary_json or "{}").get("item_summaries", [])
        item_summaries = [DailyOperationItemSummary(**item) for item in raw_items]
    except Exception:
        item_summaries = []
    try:
        raw_schedule = json.loads(run.baking_plan_snapshot_json or "[]")
        baking_schedule = [BakingDayPlanOut(**day) for day in raw_schedule]
    except Exception:
        baking_schedule = []

    return DailyOperationRunOut(
        id=run.id,
        run_code=run.run_code,
        run_type=run.run_type,
        source_label=run.source_label,
        started_at=run.started_at,
        completed_at=run.completed_at,
        business_date=run.business_date,
        total_messages_received=run.total_messages_received,
        newly_processed_messages=run.newly_processed_messages,
        duplicate_messages_skipped=run.duplicate_messages_skipped,
        orders_created=run.orders_created,
        orders_updated=run.orders_updated,
        orders_cancelled=run.orders_cancelled,
        payments_recorded=run.payments_recorded,
        messages_requiring_clarification=run.messages_requiring_clarification,
        affected_dates=affected_dates,
        item_summaries=item_summaries,
        baking_schedule=baking_schedule,
        created_at=run.created_at,
    )


def parse_uploaded_file_content(
    filename: str,
    raw_bytes: bytes,
    default_date: Optional[date] = None,
) -> List[Dict[str, Any]]:
    """Support both .json message arrays and .txt WhatsApp transcripts."""
    text = raw_bytes.decode("utf-8", errors="replace").strip()
    if filename.lower().endswith(".json") or text.startswith("{") or text.startswith("["):
        payload = json.loads(text)
        msg_list = payload.get("messages", payload) if isinstance(payload, dict) else payload
        if not isinstance(msg_list, list):
            raise ValueError("JSON file must be an array of messages or { messages: [...] }.")
        parsed: List[Dict[str, Any]] = []
        for idx, m in enumerate(msg_list):
            ts_raw = m.get("timestamp")
            if isinstance(ts_raw, str):
                ts = datetime.fromisoformat(ts_raw)
            else:
                ts = datetime.combine(default_date or date(2026, 12, 16), datetime.min.time())
            parsed.append(
                {
                    "message_id": m.get("message_id"),
                    "customer_name": m["customer_name"],
                    "timestamp": ts,
                    "text": m["text"],
                }
            )
        return parsed

    return parse_bulk_whatsapp_text(text, default_date=default_date)


def execute_daily_operations_run(
    db: Session,
    messages: List[Dict[str, Any]],
    run_type: str = "import_and_process",
    source_label: str = "Evening Batch",
    auto_commit: bool = True,
) -> DailyOperationRun:
    """
    Process a batch of WhatsApp messages idempotently, recalculate bills & baking plans,
    and persist an auditable DailyOperationRun record in the database.
    """
    settings = get_settings()
    biz_date = date.fromisoformat(settings.business_date)
    started_at = utcnow_naive()

    processor = MessageProcessorService()
    ordered = sorted(messages, key=lambda m: m["timestamp"])

    newly_processed = 0
    duplicates_skipped = 0
    orders_created = 0
    orders_updated = 0
    orders_cancelled = 0
    payments_recorded = 0
    clarifications = 0
    affected_dates_set = set()
    item_summaries: List[Dict[str, Any]] = []

    for raw in ordered:
        msg_row, outcome = processor.process_single_message_with_outcome(
            db=db,
            customer_name=raw["customer_name"],
            timestamp=raw["timestamp"],
            text=raw["text"],
            external_message_id=raw.get("message_id"),
            auto_commit=auto_commit,
        )
        action = outcome["action_taken"]
        if outcome["is_new"]:
            newly_processed += 1
        if action == "duplicate_skipped":
            duplicates_skipped += 1
        elif action == "created":
            orders_created += 1
        elif action == "updated":
            orders_updated += 1
        elif action == "cancelled":
            orders_cancelled += 1
        elif action == "payment_recorded":
            payments_recorded += 1
        elif action in ("clarification_needed", "needs_review"):
            clarifications += 1

        if outcome.get("affected_date"):
            affected_dates_set.add(outcome["affected_date"])

        item_summaries.append(
            {
                "customer_name": msg_row.customer_name,
                "timestamp": raw["timestamp"].isoformat(),
                "text": raw["text"],
                "action_taken": action,
                "order_code": outcome.get("order_code"),
                "detail": outcome.get("detail", ""),
            }
        )

    # Revalidate capacity warnings across all active dates
    active_dates = (
        db.query(Order.fulfillment_date)
        .filter(Order.status.in_(ACTIVE_ORDER_STATUSES), Order.fulfillment_date.isnot(None))
        .distinct()
        .all()
    )
    for (d_val,) in active_dates:
        refresh_capacity_warnings_for_date(db, d_val)

    affected_dates = sorted(affected_dates_set)
    baking_schedule = _build_baking_schedule_window(db, biz_date, affected_dates)
    completed_at = utcnow_naive()

    run = DailyOperationRun(
        run_code=_next_run_code(db),
        run_type=run_type,
        source_label=source_label,
        started_at=started_at,
        completed_at=completed_at,
        business_date=biz_date,
        total_messages_received=len(ordered),
        newly_processed_messages=newly_processed,
        duplicate_messages_skipped=duplicates_skipped,
        orders_created=orders_created,
        orders_updated=orders_updated,
        orders_cancelled=orders_cancelled,
        payments_recorded=payments_recorded,
        messages_requiring_clarification=clarifications,
        affected_dates_json=json.dumps(affected_dates),
        summary_json=json.dumps({"item_summaries": item_summaries}),
        baking_plan_snapshot_json=json.dumps(
            [json.loads(day.model_dump_json()) for day in baking_schedule]
        ),
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    return run


def reprocess_existing_messages(db: Session) -> DailyOperationRun:
    """
    Safely re-run idempotent processing on all existing WhatsApp messages in DB
    and revalidate all active orders, bills, and capacity plans.
    """
    existing = (
        db.query(WhatsAppMessage)
        .order_by(WhatsAppMessage.message_timestamp.asc(), WhatsAppMessage.id.asc())
        .all()
    )
    batch = [
        {
            "message_id": m.external_message_id,
            "customer_name": m.customer_name,
            "timestamp": m.message_timestamp,
            "text": m.original_text,
        }
        for m in existing
    ]
    return execute_daily_operations_run(
        db=db,
        messages=batch,
        run_type="reprocess",
        source_label="Idempotent Reprocess All Messages",
        auto_commit=True,
    )


def refresh_business_plan(db: Session) -> DailyOperationRun:
    """
    Recalculate all active orders, bills, outstanding dues, capacity warnings,
    and generate an updated baking schedule snapshot.
    """
    settings = get_settings()
    biz_date = date.fromisoformat(settings.business_date)
    started_at = utcnow_naive()

    active_orders = (
        db.query(Order)
        .options(joinedload(Order.items), joinedload(Order.customer))
        .filter(Order.status.in_(ACTIVE_ORDER_STATUSES))
        .all()
    )
    affected_dates_set = set()
    for order in active_orders:
        update_order_details(db, order=order)
        if order.fulfillment_date:
            affected_dates_set.add(order.fulfillment_date.isoformat())

    affected_dates = sorted(affected_dates_set)
    baking_schedule = _build_baking_schedule_window(db, biz_date, affected_dates)
    clarifications = (
        db.query(WhatsAppMessage)
        .filter(WhatsAppMessage.processing_status.in_(["pending_clarification", "needs_review"]))
        .count()
    )

    run = DailyOperationRun(
        run_code=_next_run_code(db),
        run_type="refresh_plan",
        source_label="Refresh Business Plan",
        started_at=started_at,
        completed_at=utcnow_naive(),
        business_date=biz_date,
        total_messages_received=0,
        newly_processed_messages=0,
        duplicate_messages_skipped=0,
        orders_created=0,
        orders_updated=len(active_orders),
        orders_cancelled=0,
        payments_recorded=0,
        messages_requiring_clarification=clarifications,
        affected_dates_json=json.dumps(affected_dates),
        summary_json=json.dumps({"item_summaries": []}),
        baking_plan_snapshot_json=json.dumps(
            [json.loads(day.model_dump_json()) for day in baking_schedule]
        ),
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    return run


def get_daily_operations_overview(db: Session) -> DailyOperationsOverviewOut:
    settings = get_settings()
    biz_date = date.fromisoformat(settings.business_date)

    runs = (
        db.query(DailyOperationRun)
        .order_by(DailyOperationRun.id.desc())
        .limit(15)
        .all()
    )
    serialized_runs = [serialize_operation_run(r) for r in runs]
    last_run = serialized_runs[0] if serialized_runs else None

    all_runs = db.query(DailyOperationRun).all()
    lifetime = {
        "total_runs": len(all_runs),
        "total_messages_received": sum(r.total_messages_received for r in all_runs),
        "newly_processed_messages": sum(r.newly_processed_messages for r in all_runs),
        "duplicate_messages_skipped": sum(r.duplicate_messages_skipped for r in all_runs),
        "orders_created": sum(r.orders_created for r in all_runs),
        "orders_updated": sum(r.orders_updated for r in all_runs),
        "orders_cancelled": sum(r.orders_cancelled for r in all_runs),
        "payments_recorded": sum(r.payments_recorded for r in all_runs),
    }

    baking_schedule = _build_baking_schedule_window(db, biz_date, [])
    billing = compute_billing_summary(db)

    return DailyOperationsOverviewOut(
        last_run=last_run,
        recent_runs=serialized_runs,
        lifetime_totals=lifetime,
        updated_baking_schedule=baking_schedule,
        billing_summary=billing,
    )
