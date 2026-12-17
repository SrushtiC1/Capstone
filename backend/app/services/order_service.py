from __future__ import annotations

import json
from datetime import date, datetime
from decimal import Decimal
from typing import Dict, List, Optional
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import (
    Customer,
    Order,
    OrderEvent,
    OrderItem,
    Payment,
    Product,
    utcnow_naive,
)
from app.services.business_rules import (
    MAX_DAILY_CAKE_KG,
    REPEAT_CUSTOMERS,
    REPEAT_DISCOUNT_RATE,
    ZERO,
    BusinessRuleError,
    calculate_order_bill,
    evaluate_daily_cake_capacity,
    round_money,
    validate_notice_period,
    validate_payment_amount,
)

ACTIVE_ORDER_STATUSES = {"Pending Confirmation", "Confirmed", "Preparing", "Ready", "Delivered"}
CONFIRMED_ORDER_STATUSES = {"Confirmed", "Preparing", "Ready", "Delivered"}
NON_REVENUE_STATUSES = {"Cancelled", "Rejected"}

VALID_STATUSES = {
    "Pending Confirmation",
    "Confirmed",
    "Preparing",
    "Ready",
    "Delivered",
    "Cancelled",
    "Rejected",
}


def get_or_create_customer(
    db: Session,
    name: str,
    phone: Optional[str] = None,
    address: Optional[str] = None,
) -> Customer:
    """Find customer case-insensitively or create a new record without inventing missing fields."""
    clean_name = " ".join(name.strip().split())
    name_lower = clean_name.lower()
    customer = db.query(Customer).filter(Customer.name_lower == name_lower).first()
    if customer:
        if phone and not customer.phone:
            customer.phone = phone.strip()
        if address and not customer.default_address:
            customer.default_address = address.strip()
        db.flush()
        return customer

    is_repeat = name_lower in REPEAT_CUSTOMERS
    customer = Customer(
        name=clean_name,
        name_lower=name_lower,
        phone=phone.strip() if phone else None,
        default_address=address.strip() if address else None,
        is_repeat_customer=is_repeat,
        discount_rate=REPEAT_DISCOUNT_RATE if is_repeat else Decimal("0.0000"),
    )
    db.add(customer)
    db.flush()
    return customer


def generate_order_code(db: Session) -> str:
    """Generate sequential human-friendly order code like BF-2026-0001."""
    max_id = db.query(func.max(Order.id)).scalar() or 0
    return f"BF-2026-{max_id + 1:04d}"


def get_existing_cake_kg_for_date(
    db: Session,
    target_date: Optional[date],
    exclude_order_id: Optional[int] = None,
) -> Decimal:
    """Sum total cake kg across all non-cancelled, non-rejected orders for a date."""
    if target_date is None:
        return ZERO
    query = db.query(Order).filter(
        Order.fulfillment_date == target_date,
        Order.status.in_(ACTIVE_ORDER_STATUSES),
    )
    if exclude_order_id is not None:
        query = query.filter(Order.id != exclude_order_id)
    orders = query.all()
    total = sum((Decimal(str(o.total_cake_kg)) for o in orders), ZERO)
    return total.quantize(Decimal("0.01"))


def refresh_capacity_warnings_for_date(db: Session, target_date: Optional[date]) -> None:
    """Re-evaluate over_capacity_warning on all active orders for target_date."""
    if target_date is None:
        return
    orders = (
        db.query(Order)
        .filter(
            Order.fulfillment_date == target_date,
            Order.status.in_(ACTIVE_ORDER_STATUSES),
        )
        .all()
    )
    total_kg = sum((Decimal(str(o.total_cake_kg)) for o in orders), ZERO)
    over = total_kg > MAX_DAILY_CAKE_KG
    for o in orders:
        o.over_capacity_warning = over and Decimal(str(o.total_cake_kg)) > ZERO
    db.flush()


def log_order_event(
    db: Session,
    event_type: str,
    description: str,
    order_id: Optional[int] = None,
    message_id: Optional[int] = None,
    metadata: Optional[Dict] = None,
) -> OrderEvent:
    ev = OrderEvent(
        order_id=order_id,
        message_id=message_id,
        event_type=event_type,
        description=description,
        metadata_json=json.dumps(metadata) if metadata else None,
    )
    db.add(ev)
    db.flush()
    return ev


def _apply_bill_to_order(
    db: Session,
    order: Order,
    raw_items: List[dict],
    customer: Customer,
) -> None:
    """Recalculate all OrderItem rows and financial totals on an Order."""
    bill = calculate_order_bill(
        raw_items=raw_items,
        is_repeat_customer=bool(customer.is_repeat_customer),
        fulfillment_type=order.fulfillment_type,
    )

    # Replace items cleanly
    order.items.clear()
    db.flush()

    products_by_name = {p.name: p for p in db.query(Product).all()}
    for item in bill.items:
        prod = products_by_name.get(item.product_name)
        order.items.append(
            OrderItem(
                product_id=prod.id if prod else None,
                product_name=item.product_name,
                quantity=item.quantity,
                unit=item.unit,
                eggless=item.eggless,
                unit_price=item.unit_price,
                surcharge_amount=item.surcharge_amount,
                line_total=item.line_total,
                pricing_breakdown=item.pricing_breakdown,
            )
        )

    order.item_subtotal = bill.item_subtotal
    order.discount_amount = bill.discount_amount
    order.discounted_total = bill.discounted_total
    order.delivery_fee = bill.delivery_fee
    order.final_amount = bill.final_amount
    order.total_cake_kg = bill.total_cake_kg

    paid = round_money(Decimal(str(order.paid_amount or ZERO)))
    order.paid_amount = paid
    order.outstanding_amount = round_money(max(ZERO, bill.final_amount - paid))


def create_order_with_rules(
    db: Session,
    customer_name: str,
    raw_items: List[dict],
    order_date: datetime,
    fulfillment_date: Optional[date],
    fulfillment_time: Optional[str],
    fulfillment_type: str,
    delivery_address: Optional[str] = None,
    phone: Optional[str] = None,
    notes: Optional[str] = None,
    bypass_notice_check: bool = False,
    source_message_id: Optional[int] = None,
) -> Order:
    """Create a new order, validate notice/pricing/capacity rules, and log audit event."""
    customer = get_or_create_customer(db, customer_name, phone=phone, address=delivery_address)

    if bypass_notice_check and fulfillment_date is not None:
        notice_status = "passed"
        is_rejected = False
        needs_time_confirmation = False
        notice_reason = "Manual override by baker."
        fulfillment_dt = None
    else:
        notice = validate_notice_period(order_date, fulfillment_date, fulfillment_time)
        notice_status = notice.status
        is_rejected = notice.is_rejected
        needs_time_confirmation = notice.needs_time_confirmation
        notice_reason = notice.reason
        fulfillment_dt = notice.fulfillment_datetime

    ft = (fulfillment_type or "unspecified").lower().strip()
    needs_clarification = fulfillment_date is None or ft == "unspecified"

    if is_rejected:
        status = "Rejected"
    elif needs_time_confirmation or needs_clarification:
        status = "Pending Confirmation"
    else:
        status = "Confirmed"

    order = Order(
        order_code=generate_order_code(db),
        customer_id=customer.id,
        order_date=order_date,
        fulfillment_date=fulfillment_date,
        fulfillment_time=fulfillment_time,
        fulfillment_datetime=fulfillment_dt,
        fulfillment_type=ft,
        delivery_address=delivery_address,
        status=status,
        needs_time_confirmation=needs_time_confirmation,
        needs_clarification=needs_clarification,
        notice_check_status=notice_status,
        notes=notes,
        rejection_reason=notice_reason if is_rejected else None,
    )
    db.add(order)
    db.flush()

    _apply_bill_to_order(db, order, raw_items, customer)

    if not is_rejected and fulfillment_date is not None:
        existing_kg = get_existing_cake_kg_for_date(db, fulfillment_date, exclude_order_id=order.id)
        cap = evaluate_daily_cake_capacity(existing_kg, Decimal(str(order.total_cake_kg)))
        if cap.over_capacity and Decimal(str(order.total_cake_kg)) > ZERO:
            order.over_capacity_warning = True
            if order.status == "Confirmed":
                order.status = "Pending Confirmation"
                order.notes = (
                    (order.notes + " | " if order.notes else "")
                    + f"Over-capacity warning: {cap.total_cake_kg} kg exceeds {cap.max_capacity_kg} kg daily limit."
                )
        refresh_capacity_warnings_for_date(db, fulfillment_date)

    log_order_event(
        db,
        event_type="rejected" if is_rejected else "created",
        description=(
            f"Order {order.order_code} rejected: {notice_reason}"
            if is_rejected
            else f"Order {order.order_code} created for {customer.name} (status: {order.status}, total: ₹{order.final_amount})."
        ),
        order_id=order.id,
        message_id=source_message_id,
        metadata={"status": order.status, "final_amount": str(order.final_amount)},
    )
    db.flush()
    return order


def update_order_details(
    db: Session,
    order: Order,
    raw_items: Optional[List[dict]] = None,
    fulfillment_date: Optional[date] = None,
    fulfillment_time: Optional[str] = None,
    fulfillment_type: Optional[str] = None,
    delivery_address: Optional[str] = None,
    status: Optional[str] = None,
    notes: Optional[str] = None,
    confirm_time_satisfied: Optional[bool] = None,
    source_message_id: Optional[int] = None,
) -> Order:
    """Update an existing order and recalculate billing, notice status, and baking capacity."""
    if status is not None and status not in VALID_STATUSES:
        raise BusinessRuleError(f"Invalid order status: {status}")

    old_date = order.fulfillment_date
    if fulfillment_date is not None:
        order.fulfillment_date = fulfillment_date
    if fulfillment_time is not None:
        order.fulfillment_time = fulfillment_time
    if fulfillment_type is not None:
        order.fulfillment_type = fulfillment_type.lower().strip()
    if delivery_address is not None:
        order.delivery_address = delivery_address
    if notes is not None:
        order.notes = notes

    if fulfillment_date is not None or fulfillment_time is not None or confirm_time_satisfied:
        notice = validate_notice_period(order.order_date, order.fulfillment_date, order.fulfillment_time)
        if confirm_time_satisfied and (notice.is_rejected or notice.needs_time_confirmation):
            raise BusinessRuleError(notice.reason)
        order.notice_check_status = notice.status
        order.needs_time_confirmation = notice.needs_time_confirmation
        order.fulfillment_datetime = notice.fulfillment_datetime
        if notice.is_rejected and status is None:
            order.status = "Rejected"
            order.rejection_reason = notice.reason
        elif not notice.is_rejected and not notice.needs_time_confirmation and order.status == "Pending Confirmation":
            if order.fulfillment_type != "unspecified" and order.fulfillment_date is not None:
                order.needs_clarification = False
                order.status = "Confirmed"

    if status is not None:
        if status in CONFIRMED_ORDER_STATUSES and order.status == "Pending Confirmation":
            notice = validate_notice_period(order.order_date, order.fulfillment_date, order.fulfillment_time)
            if notice.is_rejected or notice.needs_time_confirmation:
                raise BusinessRuleError(
                    f"Cannot confirm order before 24-hour notice rule passes: {notice.reason}"
                )
        order.status = status
        if status in CONFIRMED_ORDER_STATUSES:
            order.needs_time_confirmation = False
            order.needs_clarification = False

    if raw_items is not None:
        _apply_bill_to_order(db, order, raw_items, order.customer)
    else:
        # Still recalculate delivery fee / discount if fulfillment_type changed
        existing_raw = [
            {
                "product_name": i.product_name,
                "quantity": i.quantity,
                "eggless": i.eggless,
            }
            for i in order.items
        ]
        if existing_raw:
            _apply_bill_to_order(db, order, existing_raw, order.customer)

    order.updated_at = utcnow_naive()
    db.flush()

    if old_date and old_date != order.fulfillment_date:
        refresh_capacity_warnings_for_date(db, old_date)
    refresh_capacity_warnings_for_date(db, order.fulfillment_date)

    log_order_event(
        db,
        event_type="modified",
        description=f"Order {order.order_code} updated (status: {order.status}, final bill: ₹{order.final_amount}).",
        order_id=order.id,
        message_id=source_message_id,
    )
    db.flush()
    return order


def cancel_order(
    db: Session,
    order: Order,
    reason: str = "Cancelled by customer",
    source_message_id: Optional[int] = None,
) -> Order:
    """Cancel an order so it contributes ₹0 revenue and 0 kg baking capacity."""
    if order.status == "Cancelled":
        return order

    order.status = "Cancelled"
    order.cancellation_reason = reason
    order.over_capacity_warning = False
    order.updated_at = utcnow_naive()
    db.flush()

    refresh_capacity_warnings_for_date(db, order.fulfillment_date)

    log_order_event(
        db,
        event_type="cancelled",
        description=f"Order {order.order_code} cancelled ({reason}).",
        order_id=order.id,
        message_id=source_message_id,
    )
    db.flush()
    return order


def record_payment(
    db: Session,
    order: Order,
    amount: Decimal,
    payment_method: str,
    payment_date: Optional[datetime] = None,
    reference_note: Optional[str] = None,
    source_message_id: Optional[int] = None,
    idempotency_key: Optional[str] = None,
) -> Payment:
    """Record a payment against an order with overpayment prevention and idempotency."""
    if idempotency_key:
        existing_pay = db.query(Payment).filter(Payment.idempotency_key == idempotency_key).first()
        if existing_pay:
            return existing_pay

    if order.status in NON_REVENUE_STATUSES:
        raise BusinessRuleError(f"Cannot record payment on a {order.status.lower()} order.")

    valid_amount = validate_payment_amount(amount, Decimal(str(order.outstanding_amount)))

    payment = Payment(
        order_id=order.id,
        customer_id=order.customer_id,
        source_message_id=source_message_id,
        idempotency_key=idempotency_key,
        amount=valid_amount,
        payment_method=payment_method,
        payment_date=payment_date or utcnow_naive(),
        reference_note=reference_note,
    )
    db.add(payment)

    order.paid_amount = round_money(Decimal(str(order.paid_amount)) + valid_amount)
    order.outstanding_amount = round_money(
        max(ZERO, Decimal(str(order.final_amount)) - Decimal(str(order.paid_amount)))
    )
    order.updated_at = utcnow_naive()
    db.flush()

    log_order_event(
        db,
        event_type="payment_recorded",
        description=(
            f"Recorded ₹{valid_amount} payment via {payment_method} for {order.order_code}. "
            f"Outstanding balance: ₹{order.outstanding_amount}."
        ),
        order_id=order.id,
        message_id=source_message_id,
        metadata={"amount": str(valid_amount), "method": payment_method},
    )
    db.flush()
    return payment
