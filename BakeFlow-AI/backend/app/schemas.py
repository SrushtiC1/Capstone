from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator


class ORMBase(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------- Product & Business Rules ----------

class ProductOut(ORMBase):
    id: int
    code: str
    name: str
    category: str
    unit: str
    base_price: Decimal
    eggless_surcharge_per_unit: Decimal
    box_size: Optional[int] = None
    box_price: Optional[Decimal] = None
    is_cake: bool
    min_increment: Decimal
    active: bool


class BusinessRuleOut(ORMBase):
    id: int
    key: str
    value: str
    description: Optional[str] = None


# ---------- Order Items ----------

class OrderItemInput(BaseModel):
    product_name: str = Field(..., min_length=1, max_length=120)
    quantity: Decimal = Field(..., gt=0)
    unit: Optional[str] = None
    eggless: bool = False


class OrderItemOut(ORMBase):
    id: int
    product_id: Optional[int] = None
    product_name: str
    quantity: Decimal
    unit: str
    eggless: bool
    unit_price: Decimal
    surcharge_amount: Decimal
    line_total: Decimal
    pricing_breakdown: Optional[str] = None


# ---------- Payments ----------

class PaymentCreate(BaseModel):
    order_id: int
    amount: Decimal = Field(..., gt=0)
    payment_method: str = Field(
        ...,
        pattern="^(GPay|UPI|Cash|Bank Transfer|Unknown / Not specified)$",
    )
    payment_date: Optional[datetime] = None
    reference_note: Optional[str] = None


class PaymentOut(ORMBase):
    id: int
    order_id: int
    customer_id: int
    amount: Decimal
    payment_method: str
    payment_date: datetime
    reference_note: Optional[str] = None
    created_at: datetime
    customer_name: Optional[str] = None
    order_code: Optional[str] = None


# ---------- Order Events ----------

class OrderEventOut(ORMBase):
    id: int
    order_id: Optional[int] = None
    message_id: Optional[int] = None
    event_type: str
    description: str
    metadata_json: Optional[str] = None
    created_at: datetime


# ---------- Orders ----------

class OrderCreate(BaseModel):
    customer_name: str = Field(..., min_length=1, max_length=120)
    phone: Optional[str] = None
    fulfillment_date: Optional[date] = None
    fulfillment_time: Optional[str] = None
    fulfillment_type: str = Field("pickup", pattern="^(delivery|pickup|unspecified)$")
    delivery_address: Optional[str] = None
    items: List[OrderItemInput] = Field(..., min_length=1)
    notes: Optional[str] = None
    order_date: Optional[datetime] = None
    bypass_notice_check: bool = False


class OrderUpdate(BaseModel):
    fulfillment_date: Optional[date] = None
    fulfillment_time: Optional[str] = None
    fulfillment_type: Optional[str] = Field(None, pattern="^(delivery|pickup|unspecified)$")
    delivery_address: Optional[str] = None
    status: Optional[str] = None
    items: Optional[List[OrderItemInput]] = None
    notes: Optional[str] = None
    confirm_time_satisfied: Optional[bool] = None


class OrderCancelRequest(BaseModel):
    reason: Optional[str] = "Cancelled by customer/baker"


class OrderOut(ORMBase):
    id: int
    order_code: str
    customer_id: int
    customer_name: str
    is_repeat_customer: bool = False
    order_date: datetime
    fulfillment_date: Optional[date] = None
    fulfillment_time: Optional[str] = None
    fulfillment_datetime: Optional[datetime] = None
    fulfillment_type: str
    delivery_address: Optional[str] = None
    status: str
    needs_time_confirmation: bool
    needs_clarification: bool
    over_capacity_warning: bool
    notice_check_status: str
    item_subtotal: Decimal
    discount_amount: Decimal
    discounted_total: Decimal
    delivery_fee: Decimal
    final_amount: Decimal
    paid_amount: Decimal
    outstanding_amount: Decimal
    total_cake_kg: Decimal
    notes: Optional[str] = None
    cancellation_reason: Optional[str] = None
    rejection_reason: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    items: List[OrderItemOut] = []
    payments: List[PaymentOut] = []
    events: List[OrderEventOut] = []


# ---------- WhatsApp Messages ----------

class RawMessageInput(BaseModel):
    message_id: Optional[str] = None
    customer_name: str = Field(..., min_length=1, max_length=120)
    timestamp: datetime
    text: str = Field(..., min_length=1)


class ProcessMessagesRequest(BaseModel):
    messages: List[RawMessageInput] = Field(..., min_length=1)
    auto_commit: bool = True


class ImportMessagesTextRequest(BaseModel):
    raw_text: str = Field(..., min_length=1)
    default_date: Optional[date] = None
    auto_commit: bool = True


class ManualReviewResolveRequest(BaseModel):
    customer_name: Optional[str] = None
    items: List[OrderItemInput] = Field(..., min_length=1)
    fulfillment_date: date
    fulfillment_time: Optional[str] = None
    fulfillment_type: str = Field("delivery", pattern="^(delivery|pickup)$")
    delivery_address: Optional[str] = None
    notes: Optional[str] = None


class WhatsAppMessageOut(ORMBase):
    id: int
    external_message_id: str
    customer_id: Optional[int] = None
    customer_name: str
    message_timestamp: datetime
    original_text: str
    processing_status: str
    intent: str
    extracted_json: Dict[str, Any]
    ai_explanation: str
    ai_provider: str
    confidence: float
    requires_confirmation: bool
    linked_order_id: Optional[int] = None
    linked_order_code: Optional[str] = None
    duplicate_of_message_id: Optional[int] = None
    reviewed_by_user: bool
    created_at: datetime


class ProcessMessagesResponse(BaseModel):
    processed_count: int
    results: List[WhatsAppMessageOut]


# ---------- Customers ----------

class CustomerCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    phone: Optional[str] = None
    default_address: Optional[str] = None
    is_repeat_customer: bool = False
    notes: Optional[str] = None


class CustomerUpdate(BaseModel):
    phone: Optional[str] = None
    default_address: Optional[str] = None
    is_repeat_customer: Optional[bool] = None
    notes: Optional[str] = None


class CustomerSummaryOut(ORMBase):
    id: int
    name: str
    phone: Optional[str] = None
    default_address: Optional[str] = None
    is_repeat_customer: bool
    discount_rate: Decimal
    notes: Optional[str] = None
    order_count: int = 0
    active_order_count: int = 0
    total_spending: Decimal = Decimal("0.00")
    total_paid: Decimal = Decimal("0.00")
    outstanding_due: Decimal = Decimal("0.00")
    created_at: datetime


class CustomerDetailOut(CustomerSummaryOut):
    orders: List[OrderOut] = []
    payments: List[PaymentOut] = []


# ---------- Billing ----------

class BillingSummaryOut(BaseModel):
    confirmed_revenue: Decimal
    provisional_order_value: Decimal
    total_active_order_value: Decimal
    total_discount_given: Decimal
    total_delivery_fees: Decimal
    total_advance_received: Decimal
    total_outstanding: Decimal
    cancelled_order_value: Decimal
    rejected_order_value: Decimal
    order_count_confirmed: int
    order_count_provisional: int
    order_count_cancelled: int
    order_count_rejected: int
    revenue_by_product: List[Dict[str, Any]]
    revenue_by_date: List[Dict[str, Any]]


class CustomerDueOut(BaseModel):
    customer_id: int
    customer_name: str
    is_repeat_customer: bool
    active_orders: int
    total_billed: Decimal
    total_paid: Decimal
    outstanding_amount: Decimal
    orders: List[OrderOut]


# ---------- Baking Plan ----------

class BakingScheduleOrderItem(BaseModel):
    order_id: int
    order_code: str
    customer_name: str
    status: str
    is_provisional: bool
    needs_time_confirmation: bool
    fulfillment_type: str
    fulfillment_time: Optional[str] = None
    delivery_address: Optional[str] = None
    total_cake_kg: Decimal
    items: List[OrderItemOut]


class BakingDayPlanOut(BaseModel):
    date: date
    day_label: str
    max_cake_capacity_kg: Decimal
    confirmed_cake_kg: Decimal
    provisional_cake_kg: Decimal
    total_cake_kg: Decimal
    remaining_capacity_kg: Decimal
    excess_cake_kg: Decimal = Decimal("0.00")
    utilization_pct: float
    over_capacity: bool
    cake_breakdown: List[Dict[str, Any]]
    confirmed_cake_breakdown: List[Dict[str, Any]]
    provisional_cake_breakdown: List[Dict[str, Any]]
    brownies_count: int
    cupcakes_count: int
    cookie_jars_count: int
    confirmed_non_cake: Dict[str, int]
    provisional_non_cake: Dict[str, int]
    deliveries: List[BakingScheduleOrderItem]
    pickups: List[BakingScheduleOrderItem]
    pending_confirmations: List[BakingScheduleOrderItem]


# ---------- Replies ----------

class ReplyDraftOut(ORMBase):
    id: int
    customer_id: Optional[int] = None
    customer_name: str
    order_id: Optional[int] = None
    order_code: Optional[str] = None
    message_id: Optional[int] = None
    scenario: str
    reason: str
    original_message: str
    suggested_reply: str
    edited_reply: Optional[str] = None
    status: str
    replied_at: Optional[datetime] = None
    created_at: datetime


class MarkRepliedRequest(BaseModel):
    edited_reply: Optional[str] = None


# ---------- Dashboard ----------

class DashboardOut(BaseModel):
    business_date: date
    kpis: Dict[str, Any]
    billing_summary: BillingSummaryOut
    orders_by_status: List[Dict[str, Any]]
    revenue_chart: List[Dict[str, Any]]
    upcoming_orders: List[OrderOut]
    pending_replies: List[ReplyDraftOut]
    today_baking_plan: BakingDayPlanOut
    tomorrow_baking_plan: BakingDayPlanOut
    recent_messages: List[WhatsAppMessageOut]
    ai_provider_active: str


# ---------- Daily Operations Engine ----------

class DailyOperationsRunRequest(BaseModel):
    raw_text: Optional[str] = None
    messages: Optional[List[RawMessageInput]] = None
    default_date: Optional[date] = None
    source_label: str = "Evening Batch"
    auto_commit: bool = True


class DailyOperationItemSummary(BaseModel):
    customer_name: str
    timestamp: datetime
    text: str
    action_taken: str  # created | updated | cancelled | payment_recorded | duplicate_skipped | inquiry | clarification_needed | rejected | needs_review
    order_code: Optional[str] = None
    detail: str


class DailyOperationRunOut(ORMBase):
    id: int
    run_code: str
    run_type: str
    source_label: str
    started_at: datetime
    completed_at: datetime
    business_date: date
    total_messages_received: int
    newly_processed_messages: int
    duplicate_messages_skipped: int
    orders_created: int
    orders_updated: int
    orders_cancelled: int
    payments_recorded: int
    messages_requiring_clarification: int
    affected_dates: List[str] = []
    item_summaries: List[DailyOperationItemSummary] = []
    baking_schedule: List[BakingDayPlanOut] = []
    created_at: datetime


class DailyOperationsOverviewOut(BaseModel):
    last_run: Optional[DailyOperationRunOut] = None
    recent_runs: List[DailyOperationRunOut] = []
    lifetime_totals: Dict[str, int]
    updated_baking_schedule: List[BakingDayPlanOut] = []
    billing_summary: BillingSummaryOut

