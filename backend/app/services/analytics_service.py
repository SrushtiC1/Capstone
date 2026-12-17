from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session, joinedload

from app.config import get_settings
from app.models import Customer, DailyOperationRun, Order, OrderItem, Payment, ReplyDraft, WhatsAppMessage
from app.services.ai_extractor import AIExtractorService
from app.schemas import (
    BakingDayPlanOut,
    BakingScheduleOrderItem,
    BillingSummaryOut,
    CustomerDueOut,
    DashboardOut,
    OrderItemOut,
    OrderOut,
    PaymentOut,
    ReplyDraftOut,
    WhatsAppMessageOut,
)
from app.services.business_rules import MAX_DAILY_CAKE_KG, ZERO, evaluate_daily_cake_capacity, round_money
from app.services.order_service import ACTIVE_ORDER_STATUSES, CONFIRMED_ORDER_STATUSES


def serialize_order(order: Order) -> OrderOut:
    return OrderOut(
        id=order.id,
        order_code=order.order_code,
        customer_id=order.customer_id,
        customer_name=order.customer.name if order.customer else "Unknown",
        is_repeat_customer=bool(order.customer.is_repeat_customer) if order.customer else False,
        order_date=order.order_date,
        fulfillment_date=order.fulfillment_date,
        fulfillment_time=order.fulfillment_time,
        fulfillment_datetime=order.fulfillment_datetime,
        fulfillment_type=order.fulfillment_type,
        delivery_address=order.delivery_address,
        status=order.status,
        needs_time_confirmation=order.needs_time_confirmation,
        needs_clarification=order.needs_clarification,
        over_capacity_warning=order.over_capacity_warning,
        notice_check_status=order.notice_check_status,
        item_subtotal=Decimal(str(order.item_subtotal)),
        discount_amount=Decimal(str(order.discount_amount)),
        discounted_total=Decimal(str(order.discounted_total)),
        delivery_fee=Decimal(str(order.delivery_fee)),
        final_amount=Decimal(str(order.final_amount)),
        paid_amount=Decimal(str(order.paid_amount)),
        outstanding_amount=Decimal(str(order.outstanding_amount)),
        total_cake_kg=Decimal(str(order.total_cake_kg)),
        notes=order.notes,
        cancellation_reason=order.cancellation_reason,
        rejection_reason=order.rejection_reason,
        created_at=order.created_at,
        updated_at=order.updated_at,
        items=[OrderItemOut.model_validate(i) for i in order.items],
        payments=[
            PaymentOut(
                id=p.id,
                order_id=p.order_id,
                customer_id=p.customer_id,
                amount=Decimal(str(p.amount)),
                payment_method=p.payment_method,
                payment_date=p.payment_date,
                reference_note=p.reference_note,
                created_at=p.created_at,
                customer_name=order.customer.name if order.customer else None,
                order_code=order.order_code,
            )
            for p in order.payments
        ],
        events=order.events,
    )


def serialize_message(msg: WhatsAppMessage) -> WhatsAppMessageOut:
    import json
    try:
        extracted = json.loads(msg.extracted_json) if msg.extracted_json else {}
    except Exception:
        extracted = {}
    return WhatsAppMessageOut(
        id=msg.id,
        external_message_id=msg.external_message_id,
        customer_id=msg.customer_id,
        customer_name=msg.customer_name,
        message_timestamp=msg.message_timestamp,
        original_text=msg.original_text,
        processing_status=msg.processing_status,
        intent=msg.intent,
        extracted_json=extracted,
        ai_explanation=msg.ai_explanation,
        ai_provider=msg.ai_provider,
        confidence=msg.confidence,
        requires_confirmation=msg.requires_confirmation,
        linked_order_id=msg.linked_order_id,
        linked_order_code=msg.linked_order.order_code if msg.linked_order else None,
        duplicate_of_message_id=msg.duplicate_of_message_id,
        reviewed_by_user=msg.reviewed_by_user,
        created_at=msg.created_at,
    )


def serialize_reply(reply: ReplyDraft) -> ReplyDraftOut:
    return ReplyDraftOut(
        id=reply.id,
        customer_id=reply.customer_id,
        customer_name=reply.customer_name,
        order_id=reply.order_id,
        order_code=reply.order.order_code if reply.order else None,
        message_id=reply.message_id,
        scenario=reply.scenario,
        reason=reply.reason,
        original_message=reply.original_message,
        suggested_reply=reply.suggested_reply,
        edited_reply=reply.edited_reply,
        status=reply.status,
        replied_at=reply.replied_at,
        created_at=reply.created_at,
    )


def compute_billing_summary(
    db: Session,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> BillingSummaryOut:
    query = db.query(Order).options(joinedload(Order.items), joinedload(Order.customer))
    if start_date:
        query = query.filter(Order.fulfillment_date >= start_date)
    if end_date:
        query = query.filter(Order.fulfillment_date <= end_date)
    orders = query.all()

    confirmed_rev = ZERO
    provisional_val = ZERO
    total_discount = ZERO
    total_delivery = ZERO
    total_paid = ZERO
    total_outstanding = ZERO
    cancelled_val = ZERO
    rejected_val = ZERO

    count_confirmed = 0
    count_provisional = 0
    count_cancelled = 0
    count_rejected = 0

    product_revenue: Dict[str, Dict[str, Any]] = {}
    date_revenue: Dict[str, Dict[str, Any]] = {}

    for o in orders:
        final_amt = Decimal(str(o.final_amount))
        paid_amt = Decimal(str(o.paid_amount))
        out_amt = Decimal(str(o.outstanding_amount))
        disc_amt = Decimal(str(o.discount_amount))
        deliv_amt = Decimal(str(o.delivery_fee))

        if o.status in CONFIRMED_ORDER_STATUSES:
            confirmed_rev += final_amt
            count_confirmed += 1
        elif o.status == "Pending Confirmation":
            provisional_val += final_amt
            count_provisional += 1
        elif o.status == "Cancelled":
            cancelled_val += final_amt
            count_cancelled += 1
            continue
        elif o.status == "Rejected":
            rejected_val += final_amt
            count_rejected += 1
            continue

        # Active order contributions
        total_discount += disc_amt
        total_delivery += deliv_amt
        total_paid += paid_amt
        total_outstanding += out_amt

        d_key = o.fulfillment_date.isoformat() if o.fulfillment_date else "Unscheduled"
        if d_key not in date_revenue:
            date_revenue[d_key] = {
                "date": d_key,
                "confirmed_revenue": 0.0,
                "provisional_revenue": 0.0,
                "total_revenue": 0.0,
                "orders": 0,
            }
        if o.status in CONFIRMED_ORDER_STATUSES:
            date_revenue[d_key]["confirmed_revenue"] += float(final_amt)
        else:
            date_revenue[d_key]["provisional_revenue"] += float(final_amt)
        date_revenue[d_key]["total_revenue"] += float(final_amt)
        date_revenue[d_key]["orders"] += 1

        for item in o.items:
            p_name = item.product_name
            if p_name not in product_revenue:
                product_revenue[p_name] = {
                    "product_name": p_name,
                    "revenue": 0.0,
                    "quantity": 0.0,
                    "unit": item.unit,
                }
            product_revenue[p_name]["revenue"] += float(item.line_total)
            product_revenue[p_name]["quantity"] += float(item.quantity)

    total_active = round_money(confirmed_rev + provisional_val)

    return BillingSummaryOut(
        confirmed_revenue=round_money(confirmed_rev),
        provisional_order_value=round_money(provisional_val),
        total_active_order_value=total_active,
        total_discount_given=round_money(total_discount),
        total_delivery_fees=round_money(total_delivery),
        total_advance_received=round_money(total_paid),
        total_outstanding=round_money(total_outstanding),
        cancelled_order_value=round_money(cancelled_val),
        rejected_order_value=round_money(rejected_val),
        order_count_confirmed=count_confirmed,
        order_count_provisional=count_provisional,
        order_count_cancelled=count_cancelled,
        order_count_rejected=count_rejected,
        revenue_by_product=sorted(product_revenue.values(), key=lambda x: x["revenue"], reverse=True),
        revenue_by_date=sorted(date_revenue.values(), key=lambda x: x["date"]),
    )


def compute_customer_dues(db: Session) -> List[CustomerDueOut]:
    customers = db.query(Customer).options(joinedload(Customer.orders).joinedload(Order.items)).all()
    result: List[CustomerDueOut] = []
    for cust in customers:
        active_orders = [o for o in cust.orders if o.status in ACTIVE_ORDER_STATUSES]
        if not active_orders:
            continue
        billed = round_money(sum((Decimal(str(o.final_amount)) for o in active_orders), ZERO))
        paid = round_money(sum((Decimal(str(o.paid_amount)) for o in active_orders), ZERO))
        due = round_money(sum((Decimal(str(o.outstanding_amount)) for o in active_orders), ZERO))
        result.append(
            CustomerDueOut(
                customer_id=cust.id,
                customer_name=cust.name,
                is_repeat_customer=cust.is_repeat_customer,
                active_orders=len(active_orders),
                total_billed=billed,
                total_paid=paid,
                outstanding_amount=due,
                orders=[serialize_order(o) for o in active_orders],
            )
        )
    return sorted(result, key=lambda x: x.outstanding_amount, reverse=True)


def compute_baking_plan_for_date(db: Session, target_date: date) -> BakingDayPlanOut:
    orders = (
        db.query(Order)
        .options(joinedload(Order.items), joinedload(Order.customer))
        .filter(
            Order.fulfillment_date == target_date,
            Order.status.in_(ACTIVE_ORDER_STATUSES),
        )
        .order_by(Order.order_date.asc())
        .all()
    )

    confirmed_cake_kg = ZERO
    provisional_cake_kg = ZERO

    cake_totals: Dict[str, Decimal] = defaultdict(lambda: ZERO)
    confirmed_cake_totals: Dict[str, Decimal] = defaultdict(lambda: ZERO)
    provisional_cake_totals: Dict[str, Decimal] = defaultdict(lambda: ZERO)

    brownies = 0
    cupcakes = 0
    cookie_jars = 0

    confirmed_non_cake = {"brownies": 0, "cupcakes": 0, "cookie_jars": 0}
    provisional_non_cake = {"brownies": 0, "cupcakes": 0, "cookie_jars": 0}

    deliveries: List[BakingScheduleOrderItem] = []
    pickups: List[BakingScheduleOrderItem] = []
    pending_confirmations: List[BakingScheduleOrderItem] = []

    for o in orders:
        is_prov = o.status == "Pending Confirmation"
        sched_item = BakingScheduleOrderItem(
            order_id=o.id,
            order_code=o.order_code,
            customer_name=o.customer.name if o.customer else "Unknown",
            status=o.status,
            is_provisional=is_prov,
            needs_time_confirmation=o.needs_time_confirmation,
            fulfillment_type=o.fulfillment_type,
            fulfillment_time=o.fulfillment_time,
            delivery_address=o.delivery_address,
            total_cake_kg=Decimal(str(o.total_cake_kg)),
            items=[OrderItemOut.model_validate(i) for i in o.items],
        )
        if is_prov:
            pending_confirmations.append(sched_item)
        if o.fulfillment_type == "delivery":
            deliveries.append(sched_item)
        elif o.fulfillment_type == "pickup":
            pickups.append(sched_item)

        for item in o.items:
            qty = Decimal(str(item.quantity))
            if item.unit == "kg":
                label = f"{item.product_name}{' (Eggless)' if item.eggless else ''}"
                cake_totals[label] += qty
                if is_prov:
                    provisional_cake_kg += qty
                    provisional_cake_totals[label] += qty
                else:
                    confirmed_cake_kg += qty
                    confirmed_cake_totals[label] += qty
            else:
                cnt = int(qty)
                if item.product_name == "Brownie":
                    brownies += cnt
                    target_bucket = provisional_non_cake if is_prov else confirmed_non_cake
                    target_bucket["brownies"] += cnt
                elif item.product_name == "Cupcake":
                    cupcakes += cnt
                    target_bucket = provisional_non_cake if is_prov else confirmed_non_cake
                    target_bucket["cupcakes"] += cnt
                elif item.product_name == "Cookie Jar":
                    cookie_jars += cnt
                    target_bucket = provisional_non_cake if is_prov else confirmed_non_cake
                    target_bucket["cookie_jars"] += cnt

    cap = evaluate_daily_cake_capacity(confirmed_cake_kg + provisional_cake_kg, ZERO, MAX_DAILY_CAKE_KG)

    def _to_list(d: Dict[str, Decimal]) -> List[Dict[str, Any]]:
        return [{"label": k, "kg": float(v)} for k, v in sorted(d.items())]

    return BakingDayPlanOut(
        date=target_date,
        day_label=target_date.strftime("%A, %d %B %Y"),
        max_cake_capacity_kg=cap.max_capacity_kg,
        confirmed_cake_kg=confirmed_cake_kg.quantize(Decimal("0.01")),
        provisional_cake_kg=provisional_cake_kg.quantize(Decimal("0.01")),
        total_cake_kg=cap.total_cake_kg,
        remaining_capacity_kg=cap.remaining_capacity_kg,
        excess_cake_kg=cap.excess_cake_kg,
        utilization_pct=cap.utilization_pct,
        over_capacity=cap.over_capacity,
        cake_breakdown=_to_list(cake_totals),
        confirmed_cake_breakdown=_to_list(confirmed_cake_totals),
        provisional_cake_breakdown=_to_list(provisional_cake_totals),
        brownies_count=brownies,
        cupcakes_count=cupcakes,
        cookie_jars_count=cookie_jars,
        confirmed_non_cake=confirmed_non_cake,
        provisional_non_cake=provisional_non_cake,
        deliveries=deliveries,
        pickups=pickups,
        pending_confirmations=pending_confirmations,
    )


def compute_dashboard(
    db: Session,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> DashboardOut:
    settings = get_settings()
    biz_date = date.fromisoformat(settings.business_date)
    tomorrow = biz_date + timedelta(days=1)

    billing = compute_billing_summary(db, start_date=start_date, end_date=end_date)

    order_query = db.query(Order).options(
        joinedload(Order.items),
        joinedload(Order.customer),
        joinedload(Order.payments),
        joinedload(Order.events),
    )
    if start_date:
        order_query = order_query.filter(Order.fulfillment_date >= start_date)
    if end_date:
        order_query = order_query.filter(Order.fulfillment_date <= end_date)
    all_orders = order_query.order_by(Order.fulfillment_date.asc(), Order.order_date.asc()).all()

    status_counts: Dict[str, int] = defaultdict(int)
    for o in all_orders:
        status_counts[o.status] += 1

    orders_by_status = [{"status": k, "count": v} for k, v in status_counts.items()]

    upcoming_orders = [
        serialize_order(o)
        for o in all_orders
        if o.status in ACTIVE_ORDER_STATUSES
    ]

    active_customers_count = (
        db.query(Customer)
        .join(Order)
        .filter(Order.status.in_(ACTIVE_ORDER_STATUSES))
        .distinct()
        .count()
    )

    upcoming_deliveries = sum(
        1 for o in all_orders if o.status in ACTIVE_ORDER_STATUSES and o.fulfillment_type == "delivery"
    )

    pending_replies_rows = (
        db.query(ReplyDraft)
        .options(joinedload(ReplyDraft.order))
        .filter(ReplyDraft.status == "pending")
        .order_by(ReplyDraft.created_at.desc())
        .all()
    )
    pending_replies = [serialize_reply(r) for r in pending_replies_rows]

    recent_msgs_rows = (
        db.query(WhatsAppMessage)
        .options(joinedload(WhatsAppMessage.linked_order))
        .order_by(WhatsAppMessage.message_timestamp.desc())
        .limit(12)
        .all()
    )
    recent_messages = [serialize_message(m) for m in recent_msgs_rows]

    today_plan = compute_baking_plan_for_date(db, biz_date)
    tomorrow_plan = compute_baking_plan_for_date(db, tomorrow)

    latest_run = db.query(DailyOperationRun).order_by(DailyOperationRun.id.desc()).first()
    awaiting_time = sum(
        1 for o in all_orders if o.status in ACTIVE_ORDER_STATUSES and o.needs_time_confirmation
    )
    ai_status = AIExtractorService.get_runtime_status()

    # Next-day cake capacity KPI highlights tomorrow's baking load (plus overall 3-day window)
    kpis = {
        "total_active_orders": billing.order_count_confirmed + billing.order_count_provisional,
        "confirmed_orders": billing.order_count_confirmed,
        "provisional_orders": billing.order_count_provisional,
        "orders_awaiting_time_confirmation": awaiting_time,
        "total_revenue": float(billing.total_active_order_value),
        "confirmed_revenue": float(billing.confirmed_revenue),
        "provisional_order_value": float(billing.provisional_order_value),
        "pending_payments": float(billing.total_outstanding),
        "advance_received": float(billing.total_advance_received),
        "active_customers": active_customers_count,
        "upcoming_deliveries": upcoming_deliveries,
        "tomorrow_cake_kg": float(tomorrow_plan.total_cake_kg),
        "max_daily_cake_kg": float(MAX_DAILY_CAKE_KG),
        "tomorrow_capacity_pct": tomorrow_plan.utilization_pct,
        "tomorrow_excess_kg": float(tomorrow_plan.excess_cake_kg),
        "tomorrow_over_capacity": tomorrow_plan.over_capacity,
        "pending_replies_count": len(pending_replies),
        "latest_processing_timestamp": latest_run.completed_at.isoformat() if latest_run else None,
    }

    return DashboardOut(
        business_date=biz_date,
        kpis=kpis,
        billing_summary=billing,
        orders_by_status=orders_by_status,
        revenue_chart=billing.revenue_by_date,
        upcoming_orders=upcoming_orders,
        pending_replies=pending_replies,
        today_baking_plan=today_plan,
        tomorrow_baking_plan=tomorrow_plan,
        recent_messages=recent_messages,
        ai_provider_active=ai_status["active_provider"],
    )
