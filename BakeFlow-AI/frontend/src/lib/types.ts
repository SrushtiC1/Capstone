export type OrderStatus =
  | "Pending Confirmation"
  | "Confirmed"
  | "Preparing"
  | "Ready"
  | "Delivered"
  | "Cancelled"
  | "Rejected";

export interface OrderItem {
  id: number;
  product_id?: number | null;
  product_name: string;
  quantity: number | string;
  unit: string;
  eggless: boolean;
  unit_price: number | string;
  surcharge_amount: number | string;
  line_total: number | string;
  pricing_breakdown?: string | null;
}

export interface Payment {
  id: number;
  order_id: number;
  customer_id: number;
  amount: number | string;
  payment_method: "GPay" | "UPI" | "Cash" | "Bank Transfer" | string;
  payment_date: string;
  reference_note?: string | null;
  created_at: string;
  customer_name?: string | null;
  order_code?: string | null;
}

export interface OrderEvent {
  id: number;
  order_id?: number | null;
  message_id?: number | null;
  event_type: string;
  description: string;
  metadata_json?: string | null;
  created_at: string;
}

export interface Order {
  id: number;
  order_code: string;
  customer_id: number;
  customer_name: string;
  is_repeat_customer: boolean;
  order_date: string;
  fulfillment_date?: string | null;
  fulfillment_time?: string | null;
  fulfillment_datetime?: string | null;
  fulfillment_type: "delivery" | "pickup" | "unspecified" | string;
  delivery_address?: string | null;
  status: OrderStatus;
  needs_time_confirmation: boolean;
  needs_clarification: boolean;
  over_capacity_warning: boolean;
  notice_check_status: string;
  item_subtotal: number | string;
  discount_amount: number | string;
  discounted_total: number | string;
  delivery_fee: number | string;
  final_amount: number | string;
  paid_amount: number | string;
  outstanding_amount: number | string;
  total_cake_kg: number | string;
  notes?: string | null;
  cancellation_reason?: string | null;
  rejection_reason?: string | null;
  created_at: string;
  updated_at: string;
  items: OrderItem[];
  payments: Payment[];
  events: OrderEvent[];
}

export interface WhatsAppMessage {
  id: number;
  external_message_id: string;
  customer_id?: number | null;
  customer_name: string;
  message_timestamp: string;
  original_text: string;
  processing_status: string;
  intent: string;
  extracted_json: Record<string, unknown>;
  ai_explanation: string;
  ai_provider: string;
  confidence: number;
  requires_confirmation: boolean;
  linked_order_id?: number | null;
  linked_order_code?: string | null;
  duplicate_of_message_id?: number | null;
  reviewed_by_user: boolean;
  created_at: string;
}

export interface CustomerSummary {
  id: number;
  name: string;
  phone?: string | null;
  default_address?: string | null;
  is_repeat_customer: boolean;
  discount_rate: number | string;
  notes?: string | null;
  order_count: number;
  active_order_count: number;
  total_spending: number | string;
  total_paid: number | string;
  outstanding_due: number | string;
  created_at: string;
}

export interface CustomerDetail extends CustomerSummary {
  orders: Order[];
  payments: Payment[];
}

export interface ReplyDraft {
  id: number;
  customer_id?: number | null;
  customer_name: string;
  order_id?: number | null;
  order_code?: string | null;
  message_id?: number | null;
  scenario: string;
  reason: string;
  original_message: string;
  suggested_reply: string;
  edited_reply?: string | null;
  status: "pending" | "replied" | "dismissed" | string;
  replied_at?: string | null;
  created_at: string;
}

export interface BillingSummary {
  confirmed_revenue: number | string;
  provisional_order_value: number | string;
  total_active_order_value: number | string;
  total_discount_given: number | string;
  total_delivery_fees: number | string;
  total_advance_received: number | string;
  total_outstanding: number | string;
  cancelled_order_value: number | string;
  rejected_order_value: number | string;
  order_count_confirmed: number;
  order_count_provisional: number;
  order_count_cancelled: number;
  order_count_rejected: number;
  revenue_by_product: Array<{
    product_name: string;
    revenue: number;
    quantity: number;
    unit: string;
  }>;
  revenue_by_date: Array<{
    date: string;
    confirmed_revenue: number;
    provisional_revenue: number;
    total_revenue: number;
    orders: number;
  }>;
}

export interface CustomerDue {
  customer_id: number;
  customer_name: string;
  is_repeat_customer: boolean;
  active_orders: number;
  total_billed: number | string;
  total_paid: number | string;
  outstanding_amount: number | string;
  orders: Order[];
}

export interface BakingScheduleOrderItem {
  order_id: number;
  order_code: string;
  customer_name: string;
  status: OrderStatus;
  is_provisional: boolean;
  needs_time_confirmation: boolean;
  fulfillment_type: string;
  fulfillment_time?: string | null;
  delivery_address?: string | null;
  total_cake_kg: number | string;
  items: OrderItem[];
}

export interface BakingDayPlan {
  date: string;
  day_label: string;
  max_cake_capacity_kg: number | string;
  confirmed_cake_kg: number | string;
  provisional_cake_kg: number | string;
  total_cake_kg: number | string;
  remaining_capacity_kg: number | string;
  excess_cake_kg?: number | string;
  utilization_pct: number;
  over_capacity: boolean;
  cake_breakdown: Array<{ label: string; kg: number }>;
  confirmed_cake_breakdown: Array<{ label: string; kg: number }>;
  provisional_cake_breakdown: Array<{ label: string; kg: number }>;
  brownies_count: number;
  cupcakes_count: number;
  cookie_jars_count: number;
  confirmed_non_cake: { brownies: number; cupcakes: number; cookie_jars: number };
  provisional_non_cake: { brownies: number; cupcakes: number; cookie_jars: number };
  deliveries: BakingScheduleOrderItem[];
  pickups: BakingScheduleOrderItem[];
  pending_confirmations: BakingScheduleOrderItem[];
}

export interface DashboardData {
  business_date: string;
  kpis: {
    total_active_orders: number;
    confirmed_orders: number;
    provisional_orders: number;
    orders_awaiting_time_confirmation?: number;
    total_revenue: number;
    confirmed_revenue: number;
    provisional_order_value: number;
    pending_payments: number;
    advance_received: number;
    active_customers: number;
    upcoming_deliveries: number;
    tomorrow_cake_kg: number;
    max_daily_cake_kg: number;
    tomorrow_capacity_pct: number;
    tomorrow_excess_kg?: number;
    tomorrow_over_capacity?: boolean;
    pending_replies_count: number;
    latest_processing_timestamp?: string | null;
  };
  billing_summary: BillingSummary;
  orders_by_status: Array<{ status: string; count: number }>;
  revenue_chart: Array<{
    date: string;
    confirmed_revenue: number;
    provisional_revenue: number;
    total_revenue: number;
    orders: number;
  }>;
  upcoming_orders: Order[];
  pending_replies: ReplyDraft[];
  today_baking_plan: BakingDayPlan;
  tomorrow_baking_plan: BakingDayPlan;
  recent_messages: WhatsAppMessage[];
  ai_provider_active: string;
}

export interface DailyOperationItemSummary {
  customer_name: string;
  timestamp: string;
  text: string;
  action_taken: string;
  order_code?: string | null;
  detail: string;
}

export interface DailyOperationRun {
  id: number;
  run_code: string;
  run_type: string;
  source_label: string;
  started_at: string;
  completed_at: string;
  business_date: string;
  total_messages_received: number;
  newly_processed_messages: number;
  duplicate_messages_skipped: number;
  orders_created: number;
  orders_updated: number;
  orders_cancelled: number;
  payments_recorded: number;
  messages_requiring_clarification: number;
  affected_dates: string[];
  item_summaries: DailyOperationItemSummary[];
  baking_schedule: BakingDayPlan[];
  created_at: string;
}

export interface DailyOperationsOverview {
  last_run?: DailyOperationRun | null;
  recent_runs: DailyOperationRun[];
  lifetime_totals: {
    total_runs: number;
    total_messages_received: number;
    newly_processed_messages: number;
    duplicate_messages_skipped: number;
    orders_created: number;
    orders_updated: number;
    orders_cancelled: number;
    payments_recorded: number;
  };
  updated_baking_schedule: BakingDayPlan[];
  billing_summary: BillingSummary;
}

export interface ProductSpec {
  id: number;
  code: string;
  name: string;
  category: string;
  unit: string;
  base_price: number | string;
  eggless_surcharge_per_unit: number | string;
  box_size?: number | null;
  box_price?: number | string | null;
  is_cake: boolean;
  min_increment: number | string;
  active: boolean;
}

export interface BusinessRule {
  id: number;
  key: string;
  value: string;
  description?: string | null;
}

export interface SystemSettings {
  app_name: string;
  business_date: string;
  timezone: string;
  ai_provider_configured: string;
  ai_provider_active: string;
  gemini_configured: boolean;
  openai_configured: boolean;
  products: ProductSpec[];
  rules: BusinessRule[];
}
