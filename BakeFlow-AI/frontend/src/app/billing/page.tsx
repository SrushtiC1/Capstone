"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { CreditCard, Plus, RefreshCw, Wallet } from "lucide-react";
import { api } from "@/lib/api";
import type { BillingSummary, CustomerDue, Order, Payment } from "@/lib/types";
import { cn, formatDateShort, formatDateTime, formatINR, toNumber } from "@/lib/utils";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  ErrorBanner,
  Input,
  LoadingState,
  Modal,
  Select,
} from "@/components/ui/primitives";

export default function BillingPage() {
  const [summary, setSummary] = useState<BillingSummary | null>(null);
  const [dues, setDues] = useState<CustomerDue[]>([]);
  const [payments, setPayments] = useState<Payment[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Payment Modal
  const [payModalOrder, setPayModalOrder] = useState<Order | null>(null);
  const [payAmount, setPayAmount] = useState("");
  const [payMethod, setPayMethod] = useState<"GPay" | "UPI" | "Cash" | "Bank Transfer">("GPay");
  const [payNote, setPayNote] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const loadBilling = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);
      const [s, d, p] = await Promise.all([
        api.getBillingSummary(),
        api.getBillingDues(),
        api.getPayments(),
      ]);
      setSummary(s);
      setDues(d);
      setPayments(p);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load billing");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadBilling();
  }, [loadBilling]);

  const openPaymentModal = (order: Order) => {
    setPayModalOrder(order);
    setPayAmount(String(toNumber(order.outstanding_amount)));
    setPayMethod("GPay");
    setPayNote("");
  };

  const handleRecordPayment = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!payModalOrder) return;
    try {
      setSubmitting(true);
      setError(null);
      await api.createPayment({
        order_id: payModalOrder.id,
        amount: parseFloat(payAmount),
        payment_method: payMethod,
        reference_note: payNote || undefined,
      });
      setPayModalOrder(null);
      await loadBilling();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Payment failed");
    } finally {
      setSubmitting(false);
    }
  };

  if (loading && !summary) {
    return <LoadingState label="Loading billing and payment records..." />;
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
            Billing &amp; Payments
          </h1>
          <p className="mt-0.5 text-sm text-slate-500">
            Automated Decimal billing, repeat discounts, partial payment tracking, and outstanding dues.
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={loadBilling}>
          <RefreshCw className={cn("h-3.5 w-3.5", loading && "animate-spin")} />
          Refresh
        </Button>
      </div>

      {error && <ErrorBanner message={error} onRetry={loadBilling} />}

      {summary && (
        <>
          {/* Summary Cards */}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Card>
              <CardContent className="p-5">
                <span className="text-xs font-medium text-slate-500">
                  Total Active Order Value
                </span>
                <div className="mt-2 text-2xl font-semibold text-slate-900">
                  {formatINR(summary.total_active_order_value)}
                </div>
                <p className="mt-1 text-xs text-slate-500">
                  Confirmed: {formatINR(summary.confirmed_revenue)} • Provisional:{" "}
                  {formatINR(summary.provisional_order_value)}
                </p>
              </CardContent>
            </Card>

            <Card>
              <CardContent className="p-5">
                <span className="text-xs font-medium text-slate-500">
                  Advance / Paid Received
                </span>
                <div className="mt-2 text-2xl font-semibold text-emerald-700">
                  {formatINR(summary.total_advance_received)}
                </div>
                <p className="mt-1 text-xs text-slate-500">
                  Across {payments.length} recorded transaction(s)
                </p>
              </CardContent>
            </Card>

            <Card>
              <CardContent className="p-5">
                <span className="text-xs font-medium text-slate-500">
                  Total Outstanding Dues
                </span>
                <div className="mt-2 text-2xl font-semibold text-amber-700">
                  {formatINR(summary.total_outstanding)}
                </div>
                <p className="mt-1 text-xs text-slate-500">
                  Excludes cancelled &amp; rejected orders
                </p>
              </CardContent>
            </Card>

            <Card>
              <CardContent className="p-5">
                <span className="text-xs font-medium text-slate-500">
                  Discounts &amp; Delivery Fees
                </span>
                <div className="mt-2 text-2xl font-semibold text-slate-900">
                  {formatINR(summary.total_discount_given)}
                </div>
                <p className="mt-1 text-xs text-slate-500">
                  10% Repeat Discounts • Delivery fees: {formatINR(summary.total_delivery_fees)}
                </p>
              </CardContent>
            </Card>
          </div>

          {/* Product Revenue Chart */}
          <Card>
            <CardHeader>
              <CardTitle>Revenue Report by Product</CardTitle>
            </CardHeader>
            <CardContent>
              {summary.revenue_by_product.length === 0 ? (
                <p className="py-8 text-center text-xs text-slate-400">
                  No product revenue yet.
                </p>
              ) : (
                <div className="h-64 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart
                      data={summary.revenue_by_product}
                      layout="vertical"
                      margin={{ top: 5, right: 24, left: 40, bottom: 5 }}
                    >
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" horizontal={false} />
                      <XAxis
                        type="number"
                        tick={{ fill: "#64748B", fontSize: 12 }}
                        tickFormatter={(v) => `₹${v}`}
                      />
                      <YAxis
                        type="category"
                        dataKey="product_name"
                        width={145}
                        tick={{ fill: "#334155", fontSize: 12 }}
                      />
                      <Tooltip formatter={(val: number) => [formatINR(val), "Revenue"]} />
                      <Bar dataKey="revenue" fill="#4F46E5" radius={[0, 6, 6, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </CardContent>
          </Card>
        </>
      )}

      {/* Customer-wise Billing & Dues */}
      <Card className="overflow-hidden">
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Wallet className="h-4 w-4 text-indigo-600" />
            Customer-wise Billing &amp; Outstanding Dues
          </CardTitle>
        </CardHeader>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-slate-100 bg-slate-50/80 text-xs font-semibold text-slate-500">
                <th className="px-5 py-3">Customer</th>
                <th className="px-4 py-3">Order Breakdown</th>
                <th className="px-4 py-3 text-right">Total Billed</th>
                <th className="px-4 py-3 text-right">Paid</th>
                <th className="px-4 py-3 text-right">Outstanding</th>
                <th className="px-5 py-3 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {dues.map((d) => (
                <tr key={d.customer_id} className="hover:bg-slate-50/60">
                  <td className="px-5 py-3">
                    <div className="font-semibold text-slate-900">{d.customer_name}</div>
                    {d.is_repeat_customer && (
                      <Badge className="mt-1 border-indigo-200 bg-indigo-50 text-indigo-700">
                        Repeat 10% Off
                      </Badge>
                    )}
                  </td>
                  <td className="px-4 py-3 text-xs text-slate-600">
                    {d.orders.map((o) => (
                      <div key={o.id} className="flex items-center gap-2 py-0.5">
                        <span className="font-mono text-slate-500">{o.order_code}</span>
                        <span>• {formatDateShort(o.fulfillment_date)}</span>
                        <span className="font-medium text-slate-800">
                          ({formatINR(o.final_amount)})
                        </span>
                        {o.status === "Pending Confirmation" && (
                          <Badge className="border-amber-200 bg-amber-50 text-amber-700">
                            Provisional
                          </Badge>
                        )}
                      </div>
                    ))}
                  </td>
                  <td className="px-4 py-3 text-right font-medium text-slate-900">
                    {formatINR(d.total_billed)}
                  </td>
                  <td className="px-4 py-3 text-right font-medium text-emerald-700">
                    {formatINR(d.total_paid)}
                  </td>
                  <td className="px-4 py-3 text-right font-semibold text-amber-700">
                    {formatINR(d.outstanding_amount)}
                  </td>
                  <td className="px-5 py-3 text-right">
                    {d.orders
                      .filter((o) => toNumber(o.outstanding_amount) > 0)
                      .map((o) => (
                        <Button
                          key={o.id}
                          size="sm"
                          variant="outline"
                          onClick={() => openPaymentModal(o)}
                        >
                          <Plus className="h-3.5 w-3.5" />
                          Record Payment
                        </Button>
                      ))}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      {/* Payment History */}
      <Card className="overflow-hidden">
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <CreditCard className="h-4 w-4 text-indigo-600" />
            Payment History
          </CardTitle>
        </CardHeader>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-slate-100 bg-slate-50/80 text-xs font-semibold text-slate-500">
                <th className="px-5 py-3">Date</th>
                <th className="px-4 py-3">Customer</th>
                <th className="px-4 py-3">Order</th>
                <th className="px-4 py-3">Method</th>
                <th className="px-4 py-3">Reference</th>
                <th className="px-5 py-3 text-right">Amount</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {payments.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-5 py-8 text-center text-xs text-slate-400">
                    No payments recorded yet.
                  </td>
                </tr>
              ) : (
                payments.map((p) => (
                  <tr key={p.id}>
                    <td className="px-5 py-3 text-xs text-slate-500">
                      {formatDateTime(p.payment_date)}
                    </td>
                    <td className="px-4 py-3 font-medium text-slate-900">
                      {p.customer_name || `#${p.customer_id}`}
                    </td>
                    <td className="px-4 py-3 font-mono text-xs text-slate-600">
                      {p.order_code || `#${p.order_id}`}
                    </td>
                    <td className="px-4 py-3">
                      <Badge className="border-emerald-200 bg-emerald-50 text-emerald-700">
                        {p.payment_method}
                      </Badge>
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-500">
                      {p.reference_note || "—"}
                    </td>
                    <td className="px-5 py-3 text-right font-semibold text-emerald-700">
                      {formatINR(p.amount)}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </Card>

      {/* Record Payment Modal */}
      <Modal
        open={Boolean(payModalOrder)}
        onClose={() => setPayModalOrder(null)}
        title={`Record Payment — ${payModalOrder?.customer_name || ""}`}
        subtitle={`Order ${payModalOrder?.order_code || ""} • Outstanding: ${formatINR(
          payModalOrder?.outstanding_amount
        )}`}
      >
        {payModalOrder && (
          <form onSubmit={handleRecordPayment} className="space-y-4">
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">
                  Amount (₹)
                </label>
                <Input
                  type="number"
                  step="0.01"
                  min="1"
                  max={toNumber(payModalOrder.outstanding_amount)}
                  value={payAmount}
                  onChange={(e) => setPayAmount(e.target.value)}
                  required
                />
                <p className="mt-1 text-[11px] text-slate-400">
                  Max payable: {formatINR(payModalOrder.outstanding_amount)}
                </p>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">
                  Payment Method
                </label>
                <Select
                  value={payMethod}
                  onChange={(e) =>
                    setPayMethod(
                      e.target.value as "GPay" | "UPI" | "Cash" | "Bank Transfer"
                    )
                  }
                >
                  <option value="GPay">GPay</option>
                  <option value="UPI">UPI</option>
                  <option value="Cash">Cash</option>
                  <option value="Bank Transfer">Bank Transfer</option>
                </Select>
              </div>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">
                Reference / Note
              </label>
              <Input
                value={payNote}
                onChange={(e) => setPayNote(e.target.value)}
                placeholder="e.g. Partial advance via GPay"
              />
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <Button
                type="button"
                variant="outline"
                onClick={() => setPayModalOrder(null)}
              >
                Cancel
              </Button>
              <Button type="submit" disabled={submitting}>
                {submitting ? "Recording..." : "Save Payment"}
              </Button>
            </div>
          </form>
        )}
      </Modal>
    </div>
  );
}
