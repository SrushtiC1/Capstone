from __future__ import annotations

from datetime import date, datetime
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models import Customer, Order, utcnow_naive
from app.schemas import OrderCancelRequest, OrderCreate, OrderOut, OrderUpdate, WhatsAppMessageOut
from app.services.analytics_service import serialize_message, serialize_order
from app.services.business_rules import BusinessRuleError
from app.services.order_service import (
    cancel_order,
    create_order_with_rules,
    update_order_details,
)

router = APIRouter(prefix="/api/orders", tags=["Orders"])


def _load_order(db: Session, order_id: int) -> Order:
    order = (
        db.query(Order)
        .options(
            joinedload(Order.items),
            joinedload(Order.customer),
            joinedload(Order.payments),
            joinedload(Order.events),
            joinedload(Order.messages),
        )
        .filter(Order.id == order_id)
        .first()
    )
    if not order:
        raise HTTPException(status_code=404, detail=f"Order #{order_id} not found.")
    return order


@router.get("", response_model=List[OrderOut])
def list_orders(
    status: Optional[str] = Query(None),
    customer: Optional[str] = Query(None),
    fulfillment_date: Optional[date] = Query(None),
    db: Session = Depends(get_db),
):
    query = db.query(Order).options(
        joinedload(Order.items),
        joinedload(Order.customer),
        joinedload(Order.payments),
        joinedload(Order.events),
    )
    if status and status.lower() != "all":
        query = query.filter(Order.status == status)
    if fulfillment_date:
        query = query.filter(Order.fulfillment_date == fulfillment_date)
    if customer:
        query = query.join(Customer).filter(Customer.name.ilike(f"%{customer}%"))
    orders = query.order_by(Order.order_date.desc(), Order.id.desc()).all()
    return [serialize_order(o) for o in orders]


@router.get("/{order_id}", response_model=OrderOut)
def get_order(order_id: int, db: Session = Depends(get_db)):
    order = _load_order(db, order_id)
    return serialize_order(order)


@router.get("/{order_id}/messages", response_model=List[WhatsAppMessageOut])
def get_order_messages(order_id: int, db: Session = Depends(get_db)):
    order = _load_order(db, order_id)
    return [serialize_message(m) for m in order.messages]


@router.post("", response_model=OrderOut, status_code=201)
def create_order(payload: OrderCreate, db: Session = Depends(get_db)):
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
            customer_name=payload.customer_name,
            raw_items=raw_items,
            order_date=payload.order_date or utcnow_naive(),
            fulfillment_date=payload.fulfillment_date,
            fulfillment_time=payload.fulfillment_time,
            fulfillment_type=payload.fulfillment_type,
            delivery_address=payload.delivery_address,
            phone=payload.phone,
            notes=payload.notes,
            bypass_notice_check=payload.bypass_notice_check,
        )
        db.commit()
    except BusinessRuleError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc))

    return serialize_order(_load_order(db, order.id))


@router.put("/{order_id}", response_model=OrderOut)
def update_order(order_id: int, payload: OrderUpdate, db: Session = Depends(get_db)):
    order = _load_order(db, order_id)
    raw_items = (
        [
            {
                "product_name": i.product_name,
                "quantity": i.quantity,
                "eggless": i.eggless,
            }
            for i in payload.items
        ]
        if payload.items is not None
        else None
    )
    try:
        update_order_details(
            db=db,
            order=order,
            raw_items=raw_items,
            fulfillment_date=payload.fulfillment_date,
            fulfillment_time=payload.fulfillment_time,
            fulfillment_type=payload.fulfillment_type,
            delivery_address=payload.delivery_address,
            status=payload.status,
            notes=payload.notes,
            confirm_time_satisfied=payload.confirm_time_satisfied,
        )
        db.commit()
    except BusinessRuleError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc))

    return serialize_order(_load_order(db, order.id))


@router.post("/{order_id}/cancel", response_model=OrderOut)
def cancel_order_endpoint(
    order_id: int,
    payload: Optional[OrderCancelRequest] = None,
    db: Session = Depends(get_db),
):
    order = _load_order(db, order_id)
    reason = payload.reason if payload and payload.reason else "Cancelled by baker"
    cancel_order(db, order=order, reason=reason)
    db.commit()
    return serialize_order(_load_order(db, order.id))
