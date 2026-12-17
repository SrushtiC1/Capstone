from __future__ import annotations

from datetime import date
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models import Order, Payment
from app.schemas import BillingSummaryOut, CustomerDueOut, PaymentCreate, PaymentOut
from app.services.analytics_service import compute_billing_summary, compute_customer_dues
from app.services.business_rules import BusinessRuleError
from app.services.order_service import record_payment

router = APIRouter(prefix="/api", tags=["Billing & Payments"])


@router.get("/billing/summary", response_model=BillingSummaryOut)
def get_billing_summary(
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    db: Session = Depends(get_db),
):
    return compute_billing_summary(db, start_date=start_date, end_date=end_date)


@router.get("/billing/dues", response_model=List[CustomerDueOut])
def get_billing_dues(db: Session = Depends(get_db)):
    return compute_customer_dues(db)


@router.get("/payments", response_model=List[PaymentOut])
def list_payments(db: Session = Depends(get_db)):
    rows = (
        db.query(Payment)
        .options(joinedload(Payment.customer), joinedload(Payment.order))
        .order_by(Payment.payment_date.desc(), Payment.id.desc())
        .all()
    )
    return [
        PaymentOut(
            id=p.id,
            order_id=p.order_id,
            customer_id=p.customer_id,
            amount=p.amount,
            payment_method=p.payment_method,
            payment_date=p.payment_date,
            reference_note=p.reference_note,
            created_at=p.created_at,
            customer_name=p.customer.name if p.customer else None,
            order_code=p.order.order_code if p.order else None,
        )
        for p in rows
    ]


@router.post("/payments", response_model=PaymentOut, status_code=201)
def create_payment(payload: PaymentCreate, db: Session = Depends(get_db)):
    order = (
        db.query(Order)
        .options(joinedload(Order.customer))
        .filter(Order.id == payload.order_id)
        .first()
    )
    if not order:
        raise HTTPException(status_code=404, detail=f"Order #{payload.order_id} not found.")

    try:
        payment = record_payment(
            db=db,
            order=order,
            amount=payload.amount,
            payment_method=payload.payment_method,
            payment_date=payload.payment_date,
            reference_note=payload.reference_note,
        )
        db.commit()
        db.refresh(payment)
    except BusinessRuleError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc))

    return PaymentOut(
        id=payment.id,
        order_id=payment.order_id,
        customer_id=payment.customer_id,
        amount=payment.amount,
        payment_method=payment.payment_method,
        payment_date=payment.payment_date,
        reference_note=payment.reference_note,
        created_at=payment.created_at,
        customer_name=order.customer.name if order.customer else None,
        order_code=order.order_code,
    )
