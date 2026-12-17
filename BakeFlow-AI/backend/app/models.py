from __future__ import annotations

from datetime import datetime, date
from decimal import Decimal
from typing import List, Optional

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utcnow_naive() -> datetime:
    """Return current local-compatible naive timestamp for consistent SQLite/PostgreSQL storage."""
    return datetime.now().replace(microsecond=0)


class Customer(Base):
    __tablename__ = "customers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    name_lower: Mapped[str] = mapped_column(String(120), unique=True, index=True, nullable=False)
    phone: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    default_address: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    is_repeat_customer: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    discount_rate: Mapped[Decimal] = mapped_column(Numeric(5, 4), default=Decimal("0.0000"), nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, onupdate=utcnow_naive, nullable=False)

    orders: Mapped[List["Order"]] = relationship("Order", back_populates="customer", cascade="all, delete-orphan")
    payments: Mapped[List["Payment"]] = relationship("Payment", back_populates="customer")
    messages: Mapped[List["WhatsAppMessage"]] = relationship("WhatsAppMessage", back_populates="customer")
    replies: Mapped[List["ReplyDraft"]] = relationship("ReplyDraft", back_populates="customer")


class Product(Base):
    __tablename__ = "products"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)  # cake | pastry | bakery
    unit: Mapped[str] = mapped_column(String(32), nullable=False)  # kg | pieces
    base_price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    eggless_surcharge_per_unit: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    box_size: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    box_price: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 2), nullable=True)
    is_cake: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    min_increment: Mapped[Decimal] = mapped_column(Numeric(6, 2), default=Decimal("1.00"), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, onupdate=utcnow_naive, nullable=False)


class BusinessRule(Base):
    __tablename__ = "business_rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    key: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    value: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, onupdate=utcnow_naive, nullable=False)


class Order(Base):
    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    order_code: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"), nullable=False, index=True)

    order_date: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    fulfillment_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True, index=True)
    fulfillment_time: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    fulfillment_datetime: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    fulfillment_type: Mapped[str] = mapped_column(String(32), default="unspecified", nullable=False)  # delivery | pickup | unspecified
    delivery_address: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    status: Mapped[str] = mapped_column(String(32), default="Pending Confirmation", nullable=False, index=True)
    needs_time_confirmation: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    needs_clarification: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    over_capacity_warning: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    notice_check_status: Mapped[str] = mapped_column(String(32), default="unknown", nullable=False)

    item_subtotal: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    discount_amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    discounted_total: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    delivery_fee: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    final_amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    paid_amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    outstanding_amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    total_cake_kg: Mapped[Decimal] = mapped_column(Numeric(6, 2), default=Decimal("0.00"), nullable=False)

    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    cancellation_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    rejection_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, onupdate=utcnow_naive, nullable=False)

    customer: Mapped["Customer"] = relationship("Customer", back_populates="orders")
    items: Mapped[List["OrderItem"]] = relationship("OrderItem", back_populates="order", cascade="all, delete-orphan")
    payments: Mapped[List["Payment"]] = relationship("Payment", back_populates="order", cascade="all, delete-orphan")
    messages: Mapped[List["WhatsAppMessage"]] = relationship("WhatsAppMessage", back_populates="linked_order")
    events: Mapped[List["OrderEvent"]] = relationship("OrderEvent", back_populates="order", cascade="all, delete-orphan")
    replies: Mapped[List["ReplyDraft"]] = relationship("ReplyDraft", back_populates="order")


class OrderItem(Base):
    __tablename__ = "order_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), nullable=False, index=True)
    product_id: Mapped[Optional[int]] = mapped_column(ForeignKey("products.id"), nullable=True)
    product_name: Mapped[str] = mapped_column(String(120), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    unit: Mapped[str] = mapped_column(String(32), nullable=False)
    eggless: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    surcharge_amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    line_total: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    pricing_breakdown: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, onupdate=utcnow_naive, nullable=False)

    order: Mapped["Order"] = relationship("Order", back_populates="items")
    product: Mapped[Optional["Product"]] = relationship("Product")


class WhatsAppMessage(Base):
    __tablename__ = "whatsapp_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    external_message_id: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    content_fingerprint: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    customer_id: Mapped[Optional[int]] = mapped_column(ForeignKey("customers.id"), nullable=True, index=True)
    customer_name: Mapped[str] = mapped_column(String(120), nullable=False)
    message_timestamp: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    original_text: Mapped[str] = mapped_column(Text, nullable=False)

    processing_status: Mapped[str] = mapped_column(String(32), default="processed", nullable=False, index=True)
    intent: Mapped[str] = mapped_column(String(64), default="unknown", nullable=False)
    extracted_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    ai_explanation: Mapped[str] = mapped_column(Text, default="", nullable=False)
    ai_provider: Mapped[str] = mapped_column(String(32), default="rule_fallback", nullable=False)
    confidence: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    requires_confirmation: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    linked_order_id: Mapped[Optional[int]] = mapped_column(ForeignKey("orders.id"), nullable=True, index=True)
    duplicate_of_message_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    reviewed_by_user: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, onupdate=utcnow_naive, nullable=False)

    customer: Mapped[Optional["Customer"]] = relationship("Customer", back_populates="messages")
    linked_order: Mapped[Optional["Order"]] = relationship("Order", back_populates="messages")


class Payment(Base):
    __tablename__ = "payments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), nullable=False, index=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"), nullable=False, index=True)
    source_message_id: Mapped[Optional[int]] = mapped_column(ForeignKey("whatsapp_messages.id"), nullable=True)
    idempotency_key: Mapped[Optional[str]] = mapped_column(String(128), unique=True, nullable=True)

    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    payment_method: Mapped[str] = mapped_column(String(32), nullable=False)  # GPay | UPI | Cash | Bank Transfer
    payment_date: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    reference_note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, nullable=False)

    order: Mapped["Order"] = relationship("Order", back_populates="payments")
    customer: Mapped["Customer"] = relationship("Customer", back_populates="payments")


class ReplyDraft(Base):
    __tablename__ = "reply_drafts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    customer_id: Mapped[Optional[int]] = mapped_column(ForeignKey("customers.id"), nullable=True)
    customer_name: Mapped[str] = mapped_column(String(120), nullable=False)
    order_id: Mapped[Optional[int]] = mapped_column(ForeignKey("orders.id"), nullable=True)
    message_id: Mapped[Optional[int]] = mapped_column(ForeignKey("whatsapp_messages.id"), nullable=True)

    scenario: Mapped[str] = mapped_column(String(64), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    original_message: Mapped[str] = mapped_column(Text, nullable=False)
    suggested_reply: Mapped[str] = mapped_column(Text, nullable=False)
    edited_reply: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False, index=True)  # pending | replied | dismissed
    replied_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, onupdate=utcnow_naive, nullable=False)

    customer: Mapped[Optional["Customer"]] = relationship("Customer", back_populates="replies")
    order: Mapped[Optional["Order"]] = relationship("Order", back_populates="replies")


class OrderEvent(Base):
    __tablename__ = "order_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    order_id: Mapped[Optional[int]] = mapped_column(ForeignKey("orders.id"), nullable=True, index=True)
    message_id: Mapped[Optional[int]] = mapped_column(ForeignKey("whatsapp_messages.id"), nullable=True)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, nullable=False)

    order: Mapped[Optional["Order"]] = relationship("Order", back_populates="events")


class DailyOperationRun(Base):
    __tablename__ = "daily_operation_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    run_code: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)
    run_type: Mapped[str] = mapped_column(String(32), nullable=False)  # import_and_process | reprocess | refresh_plan | file_upload
    source_label: Mapped[str] = mapped_column(String(120), default="Evening Batch", nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    completed_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    business_date: Mapped[date] = mapped_column(Date, nullable=False)

    total_messages_received: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    newly_processed_messages: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    duplicate_messages_skipped: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    orders_created: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    orders_updated: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    orders_cancelled: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    payments_recorded: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    messages_requiring_clarification: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    affected_dates_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    summary_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    baking_plan_snapshot_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, nullable=False)

