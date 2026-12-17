from __future__ import annotations

from decimal import Decimal
from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models import Customer, Order, utcnow_naive
from app.schemas import CustomerCreate, CustomerDetailOut, CustomerSummaryOut, CustomerUpdate, PaymentOut
from app.services.analytics_service import serialize_order
from app.services.business_rules import REPEAT_DISCOUNT_RATE, ZERO, round_money
from app.services.order_service import ACTIVE_ORDER_STATUSES, get_or_create_customer

router = APIRouter(prefix="/api/customers", tags=["Customers"])


def _build_customer_summary(cust: Customer) -> CustomerSummaryOut:
    active_orders = [o for o in cust.orders if o.status in ACTIVE_ORDER_STATUSES]
    total_spending = round_money(sum((Decimal(str(o.final_amount)) for o in active_orders), ZERO))
    total_paid = round_money(sum((Decimal(str(o.paid_amount)) for o in active_orders), ZERO))
    outstanding = round_money(sum((Decimal(str(o.outstanding_amount)) for o in active_orders), ZERO))
    return CustomerSummaryOut(
        id=cust.id,
        name=cust.name,
        phone=cust.phone,
        default_address=cust.default_address,
        is_repeat_customer=cust.is_repeat_customer,
        discount_rate=Decimal(str(cust.discount_rate)),
        notes=cust.notes,
        order_count=len(cust.orders),
        active_order_count=len(active_orders),
        total_spending=total_spending,
        total_paid=total_paid,
        outstanding_due=outstanding,
        created_at=cust.created_at,
    )


@router.get("", response_model=List[CustomerSummaryOut])
def list_customers(db: Session = Depends(get_db)):
    customers = (
        db.query(Customer)
        .options(joinedload(Customer.orders))
        .order_by(Customer.name.asc())
        .all()
    )
    return [_build_customer_summary(c) for c in customers]


@router.get("/{customer_id}", response_model=CustomerDetailOut)
def get_customer(customer_id: int, db: Session = Depends(get_db)):
    cust = (
        db.query(Customer)
        .options(
            joinedload(Customer.orders).joinedload(Order.items),
            joinedload(Customer.orders).joinedload(Order.payments),
            joinedload(Customer.orders).joinedload(Order.events),
            joinedload(Customer.payments),
        )
        .filter(Customer.id == customer_id)
        .first()
    )
    if not cust:
        raise HTTPException(status_code=404, detail="Customer not found.")
    summary = _build_customer_summary(cust)
    return CustomerDetailOut(
        **summary.model_dump(),
        orders=[serialize_order(o) for o in sorted(cust.orders, key=lambda x: x.order_date, reverse=True)],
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
                customer_name=cust.name,
                order_code=p.order.order_code if p.order else None,
            )
            for p in cust.payments
        ],
    )


@router.post("", response_model=CustomerSummaryOut, status_code=201)
def create_customer(payload: CustomerCreate, db: Session = Depends(get_db)):
    cust = get_or_create_customer(db, payload.name, phone=payload.phone, address=payload.default_address)
    if payload.is_repeat_customer:
        cust.is_repeat_customer = True
        cust.discount_rate = REPEAT_DISCOUNT_RATE
    if payload.notes:
        cust.notes = payload.notes
    db.commit()
    db.refresh(cust)
    return _build_customer_summary(cust)


@router.put("/{customer_id}", response_model=CustomerSummaryOut)
def update_customer(customer_id: int, payload: CustomerUpdate, db: Session = Depends(get_db)):
    cust = db.query(Customer).options(joinedload(Customer.orders)).filter(Customer.id == customer_id).first()
    if not cust:
        raise HTTPException(status_code=404, detail="Customer not found.")
    if payload.phone is not None:
        cust.phone = payload.phone
    if payload.default_address is not None:
        cust.default_address = payload.default_address
    if payload.is_repeat_customer is not None:
        cust.is_repeat_customer = payload.is_repeat_customer
        cust.discount_rate = REPEAT_DISCOUNT_RATE if payload.is_repeat_customer else Decimal("0.0000")
    if payload.notes is not None:
        cust.notes = payload.notes
    cust.updated_at = utcnow_naive()
    db.commit()
    db.refresh(cust)
    return _build_customer_summary(cust)
