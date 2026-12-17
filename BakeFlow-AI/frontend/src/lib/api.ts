import type {
  BakingDayPlan,
  BillingSummary,
  BusinessRule,
  CustomerDetail,
  CustomerDue,
  CustomerSummary,
  DailyOperationRun,
  DailyOperationsOverview,
  DashboardData,
  Order,
  Payment,
  ReplyDraft,
  SystemSettings,
  WhatsAppMessage,
} from "./types";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

async function apiFetch<T>(path: string, options?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...(options?.headers || {}),
    },
    cache: "no-store",
  });

  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const err = await res.json();
      if (err?.detail) {
        message = typeof err.detail === "string" ? err.detail : JSON.stringify(err.detail);
      }
    } catch {
      // ignore json parse error
    }
    throw new Error(message);
  }
  return res.json() as Promise<T>;
}

export const api = {
  getHealth: () => apiFetch<{ status: string; ai_provider: string; business_date: string }>("/api/health"),

  getDashboard: (startDate?: string, endDate?: string) => {
    const params = new URLSearchParams();
    if (startDate) params.set("start_date", startDate);
    if (endDate) params.set("end_date", endDate);
    const q = params.toString();
    return apiFetch<DashboardData>(`/api/dashboard${q ? `?${q}` : ""}`);
  },

  // Messages
  getMessages: (status?: string, customer?: string) => {
    const params = new URLSearchParams();
    if (status) params.set("status", status);
    if (customer) params.set("customer", customer);
    const q = params.toString();
    return apiFetch<WhatsAppMessage[]>(`/api/messages${q ? `?${q}` : ""}`);
  },
  processMessages: (
    messages: Array<{ message_id?: string; customer_name: string; timestamp: string; text: string }>,
    autoCommit = true
  ) =>
    apiFetch<{ processed_count: number; results: WhatsAppMessage[] }>("/api/messages/process", {
      method: "POST",
      body: JSON.stringify({ messages, auto_commit: autoCommit }),
    }),
  importMessagesText: (rawText: string, defaultDate?: string, autoCommit = true) =>
    apiFetch<{ processed_count: number; results: WhatsAppMessage[] }>("/api/messages/import", {
      method: "POST",
      body: JSON.stringify({ raw_text: rawText, default_date: defaultDate || null, auto_commit: autoCommit }),
    }),
  resolveMessage: (
    messageId: number,
    payload: {
      customer_name?: string;
      items: Array<{ product_name: string; quantity: number; eggless: boolean }>;
      fulfillment_date: string;
      fulfillment_time?: string | null;
      fulfillment_type: "delivery" | "pickup";
      delivery_address?: string | null;
      notes?: string | null;
    }
  ) =>
    apiFetch<WhatsAppMessage>(`/api/messages/${messageId}/resolve`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  // Orders
  getOrders: (params?: { status?: string; customer?: string; fulfillment_date?: string }) => {
    const sp = new URLSearchParams();
    if (params?.status && params.status !== "all") sp.set("status", params.status);
    if (params?.customer) sp.set("customer", params.customer);
    if (params?.fulfillment_date) sp.set("fulfillment_date", params.fulfillment_date);
    const q = sp.toString();
    return apiFetch<Order[]>(`/api/orders${q ? `?${q}` : ""}`);
  },
  getOrder: (id: number) => apiFetch<Order>(`/api/orders/${id}`),
  getOrderMessages: (id: number) => apiFetch<WhatsAppMessage[]>(`/api/orders/${id}/messages`),
  createOrder: (payload: {
    customer_name: string;
    phone?: string | null;
    fulfillment_date?: string | null;
    fulfillment_time?: string | null;
    fulfillment_type: string;
    delivery_address?: string | null;
    items: Array<{ product_name: string; quantity: number; eggless: boolean }>;
    notes?: string | null;
    bypass_notice_check?: boolean;
  }) =>
    apiFetch<Order>("/api/orders", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateOrder: (
    id: number,
    payload: {
      fulfillment_date?: string | null;
      fulfillment_time?: string | null;
      fulfillment_type?: string | null;
      delivery_address?: string | null;
      status?: string | null;
      items?: Array<{ product_name: string; quantity: number; eggless: boolean }> | null;
      notes?: string | null;
      confirm_time_satisfied?: boolean | null;
    }
  ) =>
    apiFetch<Order>(`/api/orders/${id}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  cancelOrder: (id: number, reason?: string) =>
    apiFetch<Order>(`/api/orders/${id}/cancel`, {
      method: "POST",
      body: JSON.stringify({ reason: reason || "Cancelled by baker" }),
    }),

  // Billing & Payments
  getBillingSummary: (startDate?: string, endDate?: string) => {
    const sp = new URLSearchParams();
    if (startDate) sp.set("start_date", startDate);
    if (endDate) sp.set("end_date", endDate);
    const q = sp.toString();
    return apiFetch<BillingSummary>(`/api/billing/summary${q ? `?${q}` : ""}`);
  },
  getBillingDues: () => apiFetch<CustomerDue[]>("/api/billing/dues"),
  getPayments: () => apiFetch<Payment[]>("/api/payments"),
  createPayment: (payload: {
    order_id: number;
    amount: number;
    payment_method: string;
    payment_date?: string;
    reference_note?: string;
  }) =>
    apiFetch<Payment>("/api/payments", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  // Baking Plan
  getBakingPlan: (targetDate?: string, days = 4) => {
    const sp = new URLSearchParams();
    if (targetDate) sp.set("target_date", targetDate);
    sp.set("days", String(days));
    return apiFetch<BakingDayPlan[]>(`/api/baking-plan?${sp.toString()}`);
  },

  // Customers
  getCustomers: () => apiFetch<CustomerSummary[]>("/api/customers"),
  getCustomer: (id: number) => apiFetch<CustomerDetail>(`/api/customers/${id}`),
  createCustomer: (payload: {
    name: string;
    phone?: string | null;
    default_address?: string | null;
    is_repeat_customer?: boolean;
    notes?: string | null;
  }) =>
    apiFetch<CustomerSummary>("/api/customers", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateCustomer: (
    id: number,
    payload: {
      phone?: string | null;
      default_address?: string | null;
      is_repeat_customer?: boolean;
      notes?: string | null;
    }
  ) =>
    apiFetch<CustomerSummary>(`/api/customers/${id}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  // Replies
  getReplies: (status?: string) => {
    const q = status && status !== "all" ? `?status=${encodeURIComponent(status)}` : "";
    return apiFetch<ReplyDraft[]>(`/api/replies${q}`);
  },
  updateReplyText: (id: number, editedReply: string) =>
    apiFetch<ReplyDraft>(`/api/replies/${id}`, {
      method: "PUT",
      body: JSON.stringify({ edited_reply: editedReply }),
    }),
  markReplied: (id: number, editedReply?: string) =>
    apiFetch<ReplyDraft>(`/api/replies/${id}/mark-replied`, {
      method: "POST",
      body: JSON.stringify({ edited_reply: editedReply ?? null }),
    }),

  // Settings
  getSettings: () => apiFetch<SystemSettings>("/api/settings"),
  updateRule: (key: string, value: string) =>
    apiFetch<BusinessRule>(`/api/settings/rules/${encodeURIComponent(key)}`, {
      method: "PUT",
      body: JSON.stringify({ value }),
    }),
  resetDemoData: () =>
    apiFetch<{ status: string; message: string }>("/api/settings/reset-demo-data", {
      method: "POST",
    }),

  // Daily Operations Engine
  getOperationsOverview: () =>
    apiFetch<DailyOperationsOverview>("/api/operations"),
  runDailyOperations: (payload: {
    raw_text?: string;
    default_date?: string;
    source_label?: string;
    auto_commit?: boolean;
  }) =>
    apiFetch<DailyOperationRun>("/api/operations/run", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  uploadOperationsFile: async (
    file: File,
    defaultDate?: string,
    sourceLabel?: string
  ): Promise<DailyOperationRun> => {
    const form = new FormData();
    form.append("file", file);
    if (defaultDate) form.append("default_date", defaultDate);
    if (sourceLabel) form.append("source_label", sourceLabel);
    const res = await fetch(`${API_BASE}/api/operations/upload`, {
      method: "POST",
      body: form,
    });
    if (!res.ok) {
      let msg = `Upload failed (${res.status})`;
      try {
        const err = await res.json();
        if (err?.detail) msg = String(err.detail);
      } catch {
        // ignore
      }
      throw new Error(msg);
    }
    return res.json() as Promise<DailyOperationRun>;
  },
  reprocessMessages: () =>
    apiFetch<DailyOperationRun>("/api/operations/reprocess", {
      method: "POST",
    }),
  refreshBusinessPlan: () =>
    apiFetch<DailyOperationRun>("/api/operations/refresh-plan", {
      method: "POST",
    }),
};
