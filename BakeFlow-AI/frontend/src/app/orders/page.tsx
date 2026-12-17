"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Edit3,
  Eye,
  Plus,
  RefreshCw,
  Search,
  ShoppingBag,
  XCircle,
} from "lucide-react";
import { api } from "@/lib/api";
import type { Order, OrderStatus, WhatsAppMessage } from "@/lib/types";
import {
  cn,
  formatDateShort,
  formatDateTime,
  formatINR,
  getStatusBadgeStyle,
  toNumber,
} from "@/lib/utils";
import {
  Badge,
  Button,
  Card,
  CardContent,
  EmptyState,
  ErrorBanner,
  Input,
  LoadingState,
  Modal,
  Select,
} from "@/components/ui/primitives";

const STATUS_OPTIONS: OrderStatus[] = [
  "Pending Confirmation",
  "Confirmed",
  "Preparing",
  "Ready",
  "Delivered",
  "Cancelled",
  "Rejected",
];

const PRODUCTS = [
  "Chocolate Truffle Cake",
  "Red Velvet Cake",
  "Brownie",
  "Cupcake",
  "Cookie Jar",
];

export default function OrdersPage() {
  const [orders, setOrders] = useState<Order[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const [dateFilter, setDateFilter] = useState("");

  // Detail modal
  const [selectedOrder, setSelectedOrder] = useState<Order | null>(null);
  const [orderMessages, setOrderMessages] = useState<WhatsAppMessage[]>([]);

  // Time confirmation modal
  const [timeModalOrder, setTimeModalOrder] = useState<Order | null>(null);
  const [timeInput, setTimeInput] = useState("18:00");

  // Create/Edit modal
  const [editorOpen, setEditorOpen] = useState(false);
  const [editingOrder, setEditingOrder] = useState<Order | null>(null);
  const [formCustomer, setFormCustomer] = useState("");
  const [formDate, setFormDate] = useState("2026-12-18");
  const [formTime, setFormTime] = useState("18:00");
  const [formType, setFormType] = useState<"delivery" | "pickup">("delivery");
  const [formAddress, setFormAddress] = useState("");
  const [formStatus, setFormStatus] = useState<OrderStatus>("Confirmed");
  const [formItems, setFormItems] = useState<
    Array<{ product_name: string; quantity: number; eggless: boolean }>
  >([{ product_name: "Chocolate Truffle Cake", quantity: 1, eggless: false }]);
  const [formBypassNotice, setFormBypassNotice] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  const loadOrders = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);
      const data = await api.getOrders({
        status: statusFilter,
        customer: search || undefined,
        fulfillment_date: dateFilter || undefined,
      });
      setOrders(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load orders");
    } finally {
      setLoading(false);
    }
  }, [statusFilter, search, dateFilter]);

  useEffect(() => {
    loadOrders();
  }, [loadOrders]);

  const openDetails = async (order: Order) => {
    setSelectedOrder(order);
    try {
      const msgs = await api.getOrderMessages(order.id);
      setOrderMessages(msgs);
    } catch {
      setOrderMessages([]);
    }
  };

  const openCreateModal = () => {
    setEditingOrder(null);
    setFormCustomer("");
    setFormDate("2026-12-18");
    setFormTime("18:00");
    setFormType("delivery");
    setFormAddress("");
    setFormStatus("Confirmed");
    setFormItems([{ product_name: "Chocolate Truffle Cake", quantity: 1, eggless: false }]);
    setFormBypassNotice(false);
    setEditorOpen(true);
  };

  const openEditModal = (order: Order) => {
    setEditingOrder(order);
    setFormCustomer(order.customer_name);
    setFormDate(order.fulfillment_date || "2026-12-18");
    setFormTime(order.fulfillment_time || "");
    setFormType(
      order.fulfillment_type === "pickup" ? "pickup" : "delivery"
    );
    setFormAddress(order.delivery_address || "");
    setFormStatus(order.status);
    setFormItems(
      order.items.map((i) => ({
        product_name: i.product_name,
        quantity: toNumber(i.quantity),
        eggless: i.eggless,
      }))
    );
    setEditorOpen(true);
  };

  const handleSaveOrder = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      setSubmitting(true);
      setError(null);
      if (editingOrder) {
        await api.updateOrder(editingOrder.id, {
          fulfillment_date: formDate || null,
          fulfillment_time: formTime || null,
          fulfillment_type: formType,
          delivery_address: formType === "delivery" ? formAddress || null : null,
          status: formStatus,
          items: formItems,
        });
      } else {
        await api.createOrder({
          customer_name: formCustomer,
          fulfillment_date: formDate || null,
          fulfillment_time: formTime || null,
          fulfillment_type: formType,
          delivery_address: formType === "delivery" ? formAddress || null : null,
          items: formItems,
          bypass_notice_check: formBypassNotice,
        });
      }
      setEditorOpen(false);
      await loadOrders();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save order");
    } finally {
      setSubmitting(false);
    }
  };

  const handleQuickStatusChange = async (orderId: number, status: OrderStatus) => {
    try {
      setError(null);
      await api.updateOrder(orderId, { status });
      await loadOrders();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update status");
    }
  };

  const openTimeModal = (order: Order) => {
    setTimeModalOrder(order);
    setTimeInput(order.fulfillment_time || "18:00");
  };

  const handleConfirmTimeSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!timeModalOrder) return;
    try {
      setSubmitting(true);
      setError(null);
      await api.updateOrder(timeModalOrder.id, {
        fulfillment_time: timeInput,
        confirm_time_satisfied: true,
      });
      setTimeModalOrder(null);
      await loadOrders();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to confirm fulfillment time");
    } finally {
      setSubmitting(false);
    }
  };

  const handleCancelOrder = async (order: Order) => {
    try {
      setError(null);
      await api.cancelOrder(order.id, "Cancelled by Meera");
      await loadOrders();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to cancel order");
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
            Orders Management
          </h1>
          <p className="mt-0.5 text-sm text-slate-500">
            View, edit, update status, and inspect original WhatsApp messages and calculated bills.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Button variant="outline" size="sm" onClick={loadOrders}>
            <RefreshCw className={cn("h-3.5 w-3.5", loading && "animate-spin")} />
            Refresh
          </Button>
          <Button onClick={openCreateModal}>
            <Plus className="h-4 w-4" />
            New Order
          </Button>
        </div>
      </div>

      {error && <ErrorBanner message={error} onRetry={loadOrders} />}

      {/* Search & Filters */}
      <Card>
        <CardContent className="flex flex-col gap-3 p-4 md:flex-row md:items-center">
          <div className="relative flex-1">
            <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <Input
              placeholder="Search customer..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="pl-9"
            />
          </div>
          <Select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="md:w-52"
          >
            <option value="all">All Statuses</option>
            {STATUS_OPTIONS.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </Select>
          <div className="flex items-center gap-2">
            <Input
              type="date"
              value={dateFilter}
              onChange={(e) => setDateFilter(e.target.value)}
              className="md:w-44"
            />
            {dateFilter && (
              <Button variant="ghost" size="sm" onClick={() => setDateFilter("")}>
                Clear
              </Button>
            )}
          </div>
        </CardContent>
      </Card>

      {/* Orders Table */}
      {loading && orders.length === 0 ? (
        <LoadingState label="Loading orders..." />
      ) : orders.length === 0 ? (
        <EmptyState
          icon={<ShoppingBag className="h-5 w-5" />}
          title="No orders match your filters"
          description="Try clearing filters or create a new order directly."
        />
      ) : (
        <Card className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-100 bg-slate-50/80 font-semibold text-slate-500">
                  <th className="px-4 py-3">Order ID</th>
                  <th className="px-3 py-3">Customer</th>
                  <th className="px-3 py-3">Products</th>
                  <th className="px-3 py-3">Quantity</th>
                  <th className="px-3 py-3">Order Date</th>
                  <th className="px-3 py-3">Fulfillment Date</th>
                  <th className="px-3 py-3">Mode</th>
                  <th className="px-3 py-3 text-right">Item Total</th>
                  <th className="px-3 py-3 text-right">Discount</th>
                  <th className="px-3 py-3 text-right">Delivery</th>
                  <th className="px-3 py-3 text-right">Final</th>
                  <th className="px-3 py-3 text-right">Paid</th>
                  <th className="px-3 py-3 text-right">Due</th>
                  <th className="px-3 py-3">Payment Status</th>
                  <th className="px-3 py-3">Order Status</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {orders.map((o) => (
                  <tr key={o.id} className="hover:bg-slate-50/60">
                    <td className="px-4 py-3 font-mono text-[11px] font-medium text-slate-700">
                      {o.order_code}
                    </td>
                    <td className="px-3 py-3">
                      <div className="font-semibold text-slate-900">{o.customer_name}</div>
                      {o.is_repeat_customer && (
                        <span className="text-[10px] font-medium text-indigo-600">
                          Repeat (10% off)
                        </span>
                      )}
                    </td>
                    <td className="px-3 py-3 text-slate-700">
                      {o.items.map((i, idx) => (
                        <div key={idx}>
                          {i.product_name}
                          {i.eggless ? " (Eggless)" : ""}
                        </div>
                      ))}
                    </td>
                    <td className="px-3 py-3 text-slate-700">
                      {o.items.map((i, idx) => (
                        <div key={idx}>
                          {toNumber(i.quantity)} {i.unit}
                        </div>
                      ))}
                    </td>
                    <td className="px-3 py-3 text-slate-500">
                      {formatDateTime(o.order_date)}
                    </td>
                    <td className="px-3 py-3">
                      <div className="font-medium text-slate-800">
                        {formatDateShort(o.fulfillment_date)}
                      </div>
                      <div className="text-[11px] text-slate-400">
                        {o.fulfillment_time || (o.needs_time_confirmation ? "Time unconfirmed" : "Anytime")}
                      </div>
                    </td>
                    <td className="px-3 py-3 capitalize text-slate-600">
                      <div>{o.fulfillment_type}</div>
                      {o.delivery_address && (
                        <div className="text-[11px] text-slate-400">{o.delivery_address}</div>
                      )}
                    </td>
                    <td className="px-3 py-3 text-right text-slate-700">
                      {formatINR(o.item_subtotal)}
                    </td>
                    <td className="px-3 py-3 text-right text-emerald-700">
                      {toNumber(o.discount_amount) > 0
                        ? `-${formatINR(o.discount_amount)}`
                        : "₹0"}
                    </td>
                    <td className="px-3 py-3 text-right text-slate-700">
                      {formatINR(o.delivery_fee)}
                    </td>
                    <td className="px-3 py-3 text-right font-semibold text-slate-900">
                      {formatINR(o.final_amount)}
                    </td>
                    <td className="px-3 py-3 text-right text-emerald-700">
                      {formatINR(o.paid_amount)}
                    </td>
                    <td className="px-3 py-3 text-right font-semibold text-amber-700">
                      {formatINR(o.outstanding_amount)}
                    </td>
                    <td className="px-3 py-3">
                      {o.status === "Cancelled" || o.status === "Rejected" ? (
                        <Badge className="border-slate-200 bg-slate-50 text-slate-500">N/A</Badge>
                      ) : toNumber(o.outstanding_amount) === 0 ? (
                        <Badge className="border-emerald-200 bg-emerald-50 text-emerald-700">Paid</Badge>
                      ) : toNumber(o.paid_amount) > 0 ? (
                        <Badge className="border-indigo-200 bg-indigo-50 text-indigo-700">Partially Paid</Badge>
                      ) : (
                        <Badge className="border-amber-200 bg-amber-50 text-amber-700">Unpaid</Badge>
                      )}
                    </td>
                    <td className="px-3 py-3">
                      <div className="space-y-1">
                        <Select
                          value={o.status}
                          onChange={(e) =>
                            handleQuickStatusChange(o.id, e.target.value as OrderStatus)
                          }
                          className={cn(
                            "h-7 w-36 text-[11px] font-medium",
                            getStatusBadgeStyle(o.status)
                          )}
                        >
                          {STATUS_OPTIONS.map((s) => (
                            <option key={s} value={s}>
                              {s}
                            </option>
                          ))}
                        </Select>
                        {o.needs_time_confirmation && o.status === "Pending Confirmation" && (
                          <button
                            onClick={() => openTimeModal(o)}
                            className="inline-flex items-center gap-1 text-[10px] font-medium text-amber-700 hover:underline"
                          >
                            <AlertTriangle className="h-3 w-3" /> Enter time (24h check)
                          </button>
                        )}
                      </div>
                    </td>
                    <td className="px-4 py-3 text-right">
                      <div className="inline-flex items-center gap-1">
                        <button
                          onClick={() => openDetails(o)}
                          className="rounded p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-900"
                          title="View Details & Messages"
                        >
                          <Eye className="h-3.5 w-3.5" />
                        </button>
                        <button
                          onClick={() => openEditModal(o)}
                          className="rounded p-1.5 text-slate-500 hover:bg-slate-100 hover:text-indigo-600"
                          title="Edit Order"
                        >
                          <Edit3 className="h-3.5 w-3.5" />
                        </button>
                        {o.status !== "Cancelled" && o.status !== "Rejected" && (
                          <button
                            onClick={() => handleCancelOrder(o)}
                            className="rounded p-1.5 text-slate-500 hover:bg-rose-50 hover:text-rose-600"
                            title="Cancel Order"
                          >
                            <XCircle className="h-3.5 w-3.5" />
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {/* Order Detail Modal */}
      <Modal
        open={Boolean(selectedOrder)}
        onClose={() => setSelectedOrder(null)}
        title={`Order ${selectedOrder?.order_code || ""} — ${selectedOrder?.customer_name || ""}`}
        subtitle="Full billing breakdown, WhatsApp provenance, and audit timeline"
      >
        {selectedOrder && (
          <div className="space-y-5 text-sm">
            <div className="flex flex-wrap items-center gap-2">
              <Badge className={getStatusBadgeStyle(selectedOrder.status)}>
                {selectedOrder.status}
              </Badge>
              {selectedOrder.needs_time_confirmation && (
                <Badge className="border-amber-200 bg-amber-50 text-amber-800">
                  24h Notice Time Confirmation Needed
                </Badge>
              )}
              {selectedOrder.over_capacity_warning && (
                <Badge className="border-rose-200 bg-rose-50 text-rose-800">
                  Daily 4 kg Capacity Exceeded
                </Badge>
              )}
            </div>

            {selectedOrder.rejection_reason && (
              <div className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800">
                <strong>Rejection Reason:</strong> {selectedOrder.rejection_reason}
              </div>
            )}
            {selectedOrder.cancellation_reason && (
              <div className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800">
                <strong>Cancellation Reason:</strong> {selectedOrder.cancellation_reason}
              </div>
            )}

            <div className="rounded-xl border border-slate-200 p-4">
              <h4 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-500">
                Bill Breakdown
              </h4>
              <div className="space-y-1.5 text-xs">
                {selectedOrder.items.map((item) => (
                  <div key={item.id} className="flex justify-between">
                    <span>
                      {toNumber(item.quantity)} {item.unit} {item.product_name}
                      {item.eggless ? " (Eggless)" : ""}
                    </span>
                    <span className="font-medium">{formatINR(item.line_total)}</span>
                  </div>
                ))}
                <div className="my-2 border-t border-slate-100 pt-2 flex justify-between">
                  <span className="text-slate-500">Product Subtotal</span>
                  <span>{formatINR(selectedOrder.item_subtotal)}</span>
                </div>
                <div className="flex justify-between text-emerald-700">
                  <span>Repeat Customer Discount</span>
                  <span>-{formatINR(selectedOrder.discount_amount)}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Delivery Charge</span>
                  <span>{formatINR(selectedOrder.delivery_fee)}</span>
                </div>
                <div className="flex justify-between border-t border-slate-100 pt-2 text-sm font-semibold text-slate-900">
                  <span>Final Payable</span>
                  <span>{formatINR(selectedOrder.final_amount)}</span>
                </div>
                <div className="flex justify-between text-emerald-700">
                  <span>Paid Amount</span>
                  <span>{formatINR(selectedOrder.paid_amount)}</span>
                </div>
                <div className="flex justify-between font-semibold text-amber-700">
                  <span>Outstanding Balance</span>
                  <span>{formatINR(selectedOrder.outstanding_amount)}</span>
                </div>
              </div>
            </div>

            <div>
              <h4 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-500">
                Original WhatsApp Messages
              </h4>
              {orderMessages.length === 0 ? (
                <p className="text-xs text-slate-400">Created manually by baker.</p>
              ) : (
                <div className="space-y-2">
                  {orderMessages.map((m) => (
                    <div
                      key={m.id}
                      className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs"
                    >
                      <div className="flex justify-between text-slate-400">
                        <span>{m.customer_name}</span>
                        <span>{formatDateTime(m.message_timestamp)}</span>
                      </div>
                      <p className="mt-1 text-slate-800">&ldquo;{m.original_text}&rdquo;</p>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div>
              <h4 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-500">
                Audit Events
              </h4>
              <div className="space-y-2">
                {selectedOrder.events.map((ev) => (
                  <div key={ev.id} className="flex items-start gap-2 text-xs text-slate-600">
                    <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-indigo-500" />
                    <div>
                      <span>{ev.description}</span>
                      <span className="ml-2 text-slate-400">
                        ({formatDateTime(ev.created_at)})
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}
      </Modal>

      {/* Create / Edit Order Modal */}
      <Modal
        open={editorOpen}
        onClose={() => setEditorOpen(false)}
        title={editingOrder ? `Edit Order ${editingOrder.order_code}` : "Create New Order"}
        subtitle="Pricing, cupcake box optimization, repeat discounts, and delivery fees recalculate automatically."
      >
        <form onSubmit={handleSaveOrder} className="space-y-4">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">
                Customer Name
              </label>
              <Input
                value={formCustomer}
                onChange={(e) => setFormCustomer(e.target.value)}
                disabled={Boolean(editingOrder)}
                placeholder="e.g. Anjali"
                required
              />
            </div>
            {editingOrder && (
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">
                  Order Status
                </label>
                <Select
                  value={formStatus}
                  onChange={(e) => setFormStatus(e.target.value as OrderStatus)}
                >
                  {STATUS_OPTIONS.map((s) => (
                    <option key={s} value={s}>
                      {s}
                    </option>
                  ))}
                </Select>
              </div>
            )}
          </div>

          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <label className="text-xs font-semibold text-slate-700">Items</label>
              <Button
                type="button"
                size="sm"
                variant="outline"
                onClick={() =>
                  setFormItems([
                    ...formItems,
                    { product_name: "Cupcake", quantity: 6, eggless: false },
                  ])
                }
              >
                + Add Item
              </Button>
            </div>
            {formItems.map((item, idx) => (
              <div
                key={idx}
                className="grid grid-cols-12 items-center gap-2 rounded-lg border border-slate-200 p-2"
              >
                <div className="col-span-5">
                  <Select
                    value={item.product_name}
                    onChange={(e) => {
                      const next = [...formItems];
                      next[idx].product_name = e.target.value;
                      setFormItems(next);
                    }}
                  >
                    {PRODUCTS.map((p) => (
                      <option key={p} value={p}>
                        {p}
                      </option>
                    ))}
                  </Select>
                </div>
                <div className="col-span-3">
                  <Input
                    type="number"
                    step="0.5"
                    min="0.5"
                    value={item.quantity}
                    onChange={(e) => {
                      const next = [...formItems];
                      next[idx].quantity = parseFloat(e.target.value) || 0.5;
                      setFormItems(next);
                    }}
                  />
                </div>
                <label className="col-span-3 flex items-center gap-1.5 text-xs text-slate-700">
                  <input
                    type="checkbox"
                    checked={item.eggless}
                    onChange={(e) => {
                      const next = [...formItems];
                      next[idx].eggless = e.target.checked;
                      setFormItems(next);
                    }}
                  />
                  Eggless
                </label>
                <div className="col-span-1 text-right">
                  {formItems.length > 1 && (
                    <button
                      type="button"
                      onClick={() => setFormItems(formItems.filter((_, i) => i !== idx))}
                      className="text-xs text-rose-600 hover:underline"
                    >
                      ×
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">
                Fulfillment Date
              </label>
              <Input
                type="date"
                value={formDate}
                onChange={(e) => setFormDate(e.target.value)}
                required
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">
                Time
              </label>
              <Input
                type="time"
                value={formTime}
                onChange={(e) => setFormTime(e.target.value)}
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">
                Mode
              </label>
              <Select
                value={formType}
                onChange={(e) => setFormType(e.target.value as "delivery" | "pickup")}
              >
                <option value="delivery">Delivery</option>
                <option value="pickup">Pickup</option>
              </Select>
            </div>
          </div>

          {formType === "delivery" && (
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">
                Delivery Address
              </label>
              <Input
                value={formAddress}
                onChange={(e) => setFormAddress(e.target.value)}
                placeholder="e.g. HSR Layout"
              />
            </div>
          )}

          {!editingOrder && (
            <label className="flex items-center gap-2 text-xs text-slate-600">
              <input
                type="checkbox"
                checked={formBypassNotice}
                onChange={(e) => setFormBypassNotice(e.target.checked)}
              />
              Override 24h notice validation (manual baker exception)
            </label>
          )}

          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="outline" onClick={() => setEditorOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" disabled={submitting}>
              {submitting ? "Saving..." : editingOrder ? "Update Order" : "Create Order"}
            </Button>
          </div>
        </form>
      </Modal>

      {/* Enter Fulfillment Time & Validate 24h Modal */}
      <Modal
        open={Boolean(timeModalOrder)}
        onClose={() => setTimeModalOrder(null)}
        title={`Confirm Fulfillment Time — ${timeModalOrder?.customer_name || ""}`}
        subtitle={`Original message timestamp: ${formatDateTime(
          timeModalOrder?.order_date
        )} (Asia/Kolkata). Must be >= 24 hours later.`}
        maxWidth="max-w-md"
      >
        {timeModalOrder && (
          <form onSubmit={handleConfirmTimeSubmit} className="space-y-4">
            <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
              Requested date: <strong>{formatDateShort(timeModalOrder.fulfillment_date)}</strong> (
              {timeModalOrder.fulfillment_type}
              {timeModalOrder.delivery_address ? ` to ${timeModalOrder.delivery_address}` : ""}).
              Entering a time less than 24 hours from the original message will fail validation.
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">
                Fulfillment Time (IST)
              </label>
              <Input
                type="time"
                value={timeInput}
                onChange={(e) => setTimeInput(e.target.value)}
                required
              />
            </div>
            <div className="flex justify-end gap-2">
              <Button
                type="button"
                variant="outline"
                onClick={() => setTimeModalOrder(null)}
              >
                Cancel
              </Button>
              <Button type="submit" disabled={submitting}>
                {submitting ? "Validating..." : "Validate 24h & Confirm"}
              </Button>
            </div>
          </form>
        )}
      </Modal>
    </div>
  );
}
