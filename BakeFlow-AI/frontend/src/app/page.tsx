"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowRight,
  CalendarClock,
  Check,
  Copy,
  CreditCard,
  Flame,
  MessageSquare,
  RefreshCw,
  ShoppingBag,
  Truck,
  Users,
} from "lucide-react";
import { api } from "@/lib/api";
import type { DashboardData } from "@/lib/types";
import {
  cn,
  formatDateShort,
  formatDateTime,
  formatINR,
  formatTimeOnly,
  getStatusBadgeStyle,
} from "@/lib/utils";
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
} from "@/components/ui/primitives";
import { OrdersStatusChart, RevenueByDateChart } from "@/components/dashboard/OverviewCharts";

export default function OverviewPage() {
  const [data, setData] = useState<DashboardData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [copiedId, setCopiedId] = useState<number | null>(null);

  const loadDashboard = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);
      const res = await api.getDashboard(startDate || undefined, endDate || undefined);
      setData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load dashboard");
    } finally {
      setLoading(false);
    }
  }, [startDate, endDate]);

  useEffect(() => {
    loadDashboard();
  }, [loadDashboard]);

  const handleCopyReply = async (id: number, text: string) => {
    await navigator.clipboard.writeText(text);
    setCopiedId(id);
    setTimeout(() => setCopiedId(null), 1500);
  };

  const handleMarkReplied = async (id: number) => {
    try {
      await api.markReplied(id);
      await loadDashboard();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to mark replied");
    }
  };

  if (loading && !data) {
    return <LoadingState label="Loading BakeFlow AI executive overview..." />;
  }

  if (error && !data) {
    return <ErrorBanner message={error} onRetry={loadDashboard} />;
  }

  if (!data) return null;

  const { kpis, tomorrow_baking_plan: tomorrowPlan } = data;

  return (
    <div className="space-y-6">
      {/* Header & Date Filter Bar */}
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
            Executive Overview
          </h1>
          <p className="mt-0.5 text-sm text-slate-500">
            Live order, billing, capacity, and WhatsApp operations • AI:{" "}
            <span className="font-medium text-slate-700">
              {data.ai_provider_active === "gemini"
                ? "Gemini Live"
                : "Rule Parser Fallback"}
            </span>
            {kpis.latest_processing_timestamp && (
              <span>
                {" "}
                • Last processed: {formatDateTime(kpis.latest_processing_timestamp)}
              </span>
            )}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 py-1">
            <span className="text-xs text-slate-400">From</span>
            <Input
              type="date"
              value={startDate}
              onChange={(e) => setStartDate(e.target.value)}
              className="h-7 w-36 border-0 px-1 text-xs focus:ring-0"
            />
            <span className="text-xs text-slate-400">To</span>
            <Input
              type="date"
              value={endDate}
              onChange={(e) => setEndDate(e.target.value)}
              className="h-7 w-36 border-0 px-1 text-xs focus:ring-0"
            />
          </div>
          {(startDate || endDate) && (
            <Button
              variant="ghost"
              size="sm"
              onClick={() => {
                setStartDate("");
                setEndDate("");
              }}
            >
              Clear
            </Button>
          )}
          <Button variant="outline" size="sm" onClick={loadDashboard}>
            <RefreshCw className={cn("h-3.5 w-3.5", loading && "animate-spin")} />
            Refresh
          </Button>
        </div>
      </div>

      {error && <ErrorBanner message={error} onRetry={loadDashboard} />}

      {tomorrowPlan.over_capacity && (
        <div className="flex flex-col justify-between gap-3 rounded-xl border border-rose-300 bg-rose-50 px-5 py-4 text-sm text-rose-900 sm:flex-row sm:items-center">
          <div className="flex items-start gap-3">
            <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-rose-600" />
            <div>
              <div className="font-semibold text-rose-900">
                HIGH PRIORITY OVER-CAPACITY WARNING ({formatDateShort(tomorrowPlan.date)})
              </div>
              <p className="mt-0.5 text-xs text-rose-800">
                Total potential cake demand is{" "}
                <strong>{tomorrowPlan.total_cake_kg} kg</strong> against the{" "}
                <strong>{tomorrowPlan.max_cake_capacity_kg} kg</strong> daily limit (
                <strong>+{kpis.tomorrow_excess_kg ?? tomorrowPlan.excess_cake_kg ?? 0} kg excess</strong>,{" "}
                {tomorrowPlan.utilization_pct}% utilization). All{" "}
                {kpis.orders_awaiting_time_confirmation ?? kpis.provisional_orders} time-pending orders
                remain provisional—review or reschedule before confirming.
              </p>
            </div>
          </div>
          <Link
            href="/baking-planner"
            className="shrink-0 rounded-lg bg-rose-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-rose-700"
          >
            Resolve in Baking Planner
          </Link>
        </div>
      )}

      {/* 6 Executive KPI Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
        <Card>
          <CardContent className="p-5">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-slate-500">Active Orders</span>
              <span className="rounded-lg bg-indigo-50 p-2 text-indigo-600">
                <ShoppingBag className="h-4 w-4" />
              </span>
            </div>
            <div className="mt-2 flex items-baseline gap-2">
              <span className="text-2xl font-semibold text-slate-900">
                {kpis.total_active_orders}
              </span>
              <span className="text-xs text-slate-500">
                {kpis.confirmed_orders} confirmed • {kpis.orders_awaiting_time_confirmation ?? kpis.provisional_orders} awaiting time
              </span>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="p-5">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-slate-500">
                Active Order Value
              </span>
              <span className="rounded-lg bg-emerald-50 p-2 text-emerald-600">
                <CreditCard className="h-4 w-4" />
              </span>
            </div>
            <div className="mt-2 text-2xl font-semibold text-slate-900">
              {formatINR(kpis.total_revenue)}
            </div>
            <p className="mt-1 text-xs text-slate-500">
              Confirmed: {formatINR(kpis.confirmed_revenue)} • Provisional:{" "}
              {formatINR(kpis.provisional_order_value)}
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="p-5">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-slate-500">Pending Payments</span>
              <span className="rounded-lg bg-amber-50 p-2 text-amber-600">
                <CreditCard className="h-4 w-4" />
              </span>
            </div>
            <div className="mt-2 text-2xl font-semibold text-slate-900">
              {formatINR(kpis.pending_payments)}
            </div>
            <p className="mt-1 text-xs text-slate-500">
              Advance received: {formatINR(kpis.advance_received)}
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="p-5">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-slate-500">Active Customers</span>
              <span className="rounded-lg bg-blue-50 p-2 text-blue-600">
                <Users className="h-4 w-4" />
              </span>
            </div>
            <div className="mt-2 text-2xl font-semibold text-slate-900">
              {kpis.active_customers}
            </div>
            <p className="mt-1 text-xs text-slate-500">
              Repeat-discount members tracked
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="p-5">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-slate-500">Upcoming Deliveries</span>
              <span className="rounded-lg bg-violet-50 p-2 text-violet-600">
                <Truck className="h-4 w-4" />
              </span>
            </div>
            <div className="mt-2 text-2xl font-semibold text-slate-900">
              {kpis.upcoming_deliveries}
            </div>
            <p className="mt-1 text-xs text-slate-500">
              Active delivery dispatches scheduled
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="p-5">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-slate-500">
                Tomorrow Cake Capacity
              </span>
              <span
                className={cn(
                  "rounded-lg p-2",
                  tomorrowPlan.over_capacity
                    ? "bg-rose-50 text-rose-600"
                    : "bg-indigo-50 text-indigo-600"
                )}
              >
                <Flame className="h-4 w-4" />
              </span>
            </div>
            <div className="mt-2 flex items-baseline gap-2">
              <span className="text-2xl font-semibold text-slate-900">
                {kpis.tomorrow_cake_kg} / {kpis.max_daily_cake_kg} kg
              </span>
              <span
                className={cn(
                  "text-xs font-semibold",
                  tomorrowPlan.over_capacity ? "text-rose-600" : "text-indigo-600"
                )}
              >
                {kpis.tomorrow_capacity_pct}%
                {tomorrowPlan.over_capacity &&
                  ` (+${kpis.tomorrow_excess_kg ?? tomorrowPlan.excess_cake_kg ?? 0} kg over)`}
              </span>
            </div>
            <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-slate-100">
              <div
                className={cn(
                  "h-full rounded-full transition-all",
                  tomorrowPlan.over_capacity ? "bg-rose-500" : "bg-indigo-600"
                )}
                style={{ width: `${Math.min(100, kpis.tomorrow_capacity_pct)}%` }}
              />
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Charts Row */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader>
            <div>
              <CardTitle>Revenue Overview by Fulfillment Date</CardTitle>
              <p className="text-xs text-slate-500">
                Confirmed revenue (indigo) vs provisional time-confirmation orders (amber)
              </p>
            </div>
            <Link
              href="/billing"
              className="inline-flex items-center gap-1 text-xs font-medium text-indigo-600 hover:text-indigo-700"
            >
              Billing <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </CardHeader>
          <CardContent>
            <RevenueByDateChart data={data.revenue_chart} />
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Orders by Status</CardTitle>
            <Link
              href="/orders"
              className="inline-flex items-center gap-1 text-xs font-medium text-indigo-600 hover:text-indigo-700"
            >
              All orders <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </CardHeader>
          <CardContent>
            <OrdersStatusChart data={data.orders_by_status} />
          </CardContent>
        </Card>
      </div>

      {/* Middle Grid: Baking Schedule & Pending Replies */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        {/* Tomorrow's / Today's Baking Schedule */}
        <Card>
          <CardHeader>
            <div>
              <CardTitle className="flex items-center gap-2">
                <CalendarClock className="h-4 w-4 text-indigo-600" />
                Baking Schedule ({formatDateShort(tomorrowPlan.date)})
              </CardTitle>
              <p className="text-xs text-slate-500">
                Today ({formatDateShort(data.today_baking_plan.date)}):{" "}
                {data.today_baking_plan.total_cake_kg} kg • Next day load shown below
              </p>
            </div>
            <Link
              href="/baking-planner"
              className="inline-flex items-center gap-1 text-xs font-medium text-indigo-600 hover:text-indigo-700"
            >
              Full Planner <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="rounded-xl border border-slate-200/80 bg-slate-50/70 p-4">
              <div className="flex items-center justify-between text-xs font-medium">
                <span className="text-slate-600">Cake Production Load</span>
                <span className="text-slate-900">
                  {tomorrowPlan.total_cake_kg} kg / {tomorrowPlan.max_cake_capacity_kg} kg (
                  {tomorrowPlan.remaining_capacity_kg} kg left)
                </span>
              </div>
              <div className="mt-2 flex h-2.5 w-full overflow-hidden rounded-full bg-slate-200">
                <div
                  className="bg-indigo-600"
                  style={{
                    width: `${
                      (Number(tomorrowPlan.confirmed_cake_kg) /
                        Number(tomorrowPlan.max_cake_capacity_kg)) *
                      100
                    }%`,
                  }}
                  title="Confirmed cake kg"
                />
                <div
                  className="bg-amber-400"
                  style={{
                    width: `${
                      (Number(tomorrowPlan.provisional_cake_kg) /
                        Number(tomorrowPlan.max_cake_capacity_kg)) *
                      100
                    }%`,
                  }}
                  title="Provisional cake kg"
                />
              </div>
              {Number(tomorrowPlan.provisional_cake_kg) > 0 && (
                <div className="mt-2 flex items-center gap-1.5 text-xs text-amber-700">
                  <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
                  <span>
                    Includes {tomorrowPlan.provisional_cake_kg} kg provisional demand pending
                    notice-time confirmation.
                  </span>
                </div>
              )}
            </div>

            <div className="space-y-2">
              {tomorrowPlan.cake_breakdown.map((b) => (
                <div
                  key={b.label}
                  className="flex items-center justify-between rounded-lg border border-slate-100 px-3 py-2 text-sm"
                >
                  <span className="font-medium text-slate-700">{b.label}</span>
                  <span className="font-semibold text-slate-900">{b.kg} kg</span>
                </div>
              ))}
              {tomorrowPlan.brownies_count > 0 && (
                <div className="flex items-center justify-between rounded-lg border border-slate-100 px-3 py-2 text-sm">
                  <span className="font-medium text-slate-700">Brownies</span>
                  <span className="font-semibold text-slate-900">
                    {tomorrowPlan.brownies_count} pcs
                  </span>
                </div>
              )}
              {tomorrowPlan.cupcakes_count > 0 && (
                <div className="flex items-center justify-between rounded-lg border border-slate-100 px-3 py-2 text-sm">
                  <span className="font-medium text-slate-700">Cupcakes</span>
                  <span className="font-semibold text-slate-900">
                    {tomorrowPlan.cupcakes_count} pcs
                  </span>
                </div>
              )}
              {tomorrowPlan.cookie_jars_count > 0 && (
                <div className="flex items-center justify-between rounded-lg border border-slate-100 px-3 py-2 text-sm">
                  <span className="font-medium text-slate-700">Cookie Jars</span>
                  <span className="font-semibold text-slate-900">
                    {tomorrowPlan.cookie_jars_count} jars
                  </span>
                </div>
              )}
            </div>
          </CardContent>
        </Card>

        {/* Pending Customer Replies */}
        <Card>
          <CardHeader>
            <div>
              <CardTitle className="flex items-center gap-2">
                <MessageSquare className="h-4 w-4 text-indigo-600" />
                Pending Customer Replies ({data.pending_replies.length})
              </CardTitle>
              <p className="text-xs text-slate-500">
                Draft WhatsApp responses ready to review, copy, and mark replied
              </p>
            </div>
            <Link
              href="/assistant"
              className="inline-flex items-center gap-1 text-xs font-medium text-indigo-600 hover:text-indigo-700"
            >
              Reply Queue <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </CardHeader>
          <CardContent className="space-y-3">
            {data.pending_replies.length === 0 ? (
              <p className="py-8 text-center text-xs text-slate-400">
                All customer replies have been handled.
              </p>
            ) : (
              data.pending_replies.slice(0, 4).map((reply) => {
                const replyBody = reply.edited_reply || reply.suggested_reply;
                return (
                  <div
                    key={reply.id}
                    className="rounded-xl border border-slate-200/80 bg-slate-50/40 p-3.5"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span className="text-sm font-semibold text-slate-900">
                          {reply.customer_name}
                        </span>
                        <Badge className="bg-indigo-50 text-indigo-700 border-indigo-200">
                          {reply.scenario.replace(/_/g, " ")}
                        </Badge>
                      </div>
                      <div className="flex items-center gap-1.5">
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={() => handleCopyReply(reply.id, replyBody)}
                        >
                          {copiedId === reply.id ? (
                            <Check className="h-3 w-3 text-emerald-600" />
                          ) : (
                            <Copy className="h-3 w-3" />
                          )}
                          {copiedId === reply.id ? "Copied" : "Copy"}
                        </Button>
                        <Button
                          variant="secondary"
                          size="sm"
                          onClick={() => handleMarkReplied(reply.id)}
                        >
                          Mark Replied
                        </Button>
                      </div>
                    </div>
                    <p className="mt-1.5 text-xs text-slate-500">{reply.reason}</p>
                    <p className="mt-2 rounded-lg border border-slate-200/70 bg-white p-2.5 text-xs text-slate-700">
                      {replyBody}
                    </p>
                  </div>
                );
              })
            )}
          </CardContent>
        </Card>
      </div>

      {/* Bottom Grid: Upcoming Orders & Recent WhatsApp Messages */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>Upcoming Active Orders</CardTitle>
            <Link
              href="/orders"
              className="inline-flex items-center gap-1 text-xs font-medium text-indigo-600 hover:text-indigo-700"
            >
              Manage Orders <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </CardHeader>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-slate-100 bg-slate-50/70 text-xs font-medium text-slate-500">
                  <th className="px-5 py-3">Customer</th>
                  <th className="px-4 py-3">Items</th>
                  <th className="px-4 py-3">Fulfillment</th>
                  <th className="px-4 py-3 text-right">Bill</th>
                  <th className="px-4 py-3 text-right">Due</th>
                  <th className="px-5 py-3">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.upcoming_orders.map((order) => (
                  <tr key={order.id} className="hover:bg-slate-50/60">
                    <td className="px-5 py-3">
                      <div className="font-medium text-slate-900">
                        {order.customer_name}
                      </div>
                      <div className="text-xs text-slate-400">{order.order_code}</div>
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-700">
                      {order.items
                        .map(
                          (i) =>
                            `${i.quantity} ${i.unit === "kg" ? "kg" : "×"} ${i.product_name}${
                              i.eggless ? " (Eggless)" : ""
                            }`
                        )
                        .join(", ")}
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-600">
                      <div>{formatDateShort(order.fulfillment_date)}</div>
                      <div className="capitalize text-slate-400">
                        {order.fulfillment_type}
                        {order.delivery_address ? ` • ${order.delivery_address}` : ""}
                      </div>
                    </td>
                    <td className="px-4 py-3 text-right font-medium text-slate-900">
                      {formatINR(order.final_amount)}
                    </td>
                    <td className="px-4 py-3 text-right font-medium text-amber-700">
                      {formatINR(order.outstanding_amount)}
                    </td>
                    <td className="px-5 py-3">
                      <Badge className={getStatusBadgeStyle(order.status)}>
                        {order.status}
                      </Badge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Recent WhatsApp Messages</CardTitle>
            <Link
              href="/inbox"
              className="inline-flex items-center gap-1 text-xs font-medium text-indigo-600 hover:text-indigo-700"
            >
              Inbox <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </CardHeader>
          <CardContent className="space-y-3">
            {data.recent_messages.slice(0, 6).map((msg) => (
              <div
                key={msg.id}
                className="rounded-lg border border-slate-100 bg-slate-50/50 p-3"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-semibold text-slate-900">
                    {msg.customer_name}
                  </span>
                  <span className="text-[11px] text-slate-400">
                    {formatTimeOnly(msg.message_timestamp)}
                  </span>
                </div>
                <p className="mt-1 line-clamp-2 text-xs text-slate-600">
                  &ldquo;{msg.original_text}&rdquo;
                </p>
                <div className="mt-2 flex items-center justify-between">
                  <Badge className={getStatusBadgeStyle(msg.processing_status)}>
                    {msg.processing_status.replace(/_/g, " ")}
                  </Badge>
                  <span className="text-[11px] text-slate-400">
                    {Math.round(msg.confidence * 100)}% conf.
                  </span>
                </div>
              </div>
            ))}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
