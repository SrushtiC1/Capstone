"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  CalendarDays,
  ChefHat,
  Clock,
  Package,
  RefreshCw,
  Truck,
} from "lucide-react";
import { api } from "@/lib/api";
import type { BakingDayPlan } from "@/lib/types";
import { cn, formatDateShort, getStatusBadgeStyle, toNumber } from "@/lib/utils";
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

export default function BakingPlannerPage() {
  const [plans, setPlans] = useState<BakingDayPlan[]>([]);
  const [startDate, setStartDate] = useState("2026-12-16");
  const [selectedDay, setSelectedDay] = useState("2026-12-17");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadPlans = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);
      const res = await api.getBakingPlan(startDate, 4);
      setPlans(res);
      if (res.length > 0 && !res.some((p) => p.date === selectedDay)) {
        setSelectedDay(res[1]?.date || res[0].date);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load baking plan");
    } finally {
      setLoading(false);
    }
  }, [startDate, selectedDay]);

  useEffect(() => {
    loadPlans();
  }, [loadPlans]);

  const activePlan = plans.find((p) => p.date === selectedDay) || plans[0];

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
            Baking Planner
          </h1>
          <p className="mt-0.5 text-sm text-slate-500">
            Daily oven capacity (4 kg max cakes), provisional vs confirmed loads, and dispatch schedules.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <div className="flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-1">
            <CalendarDays className="h-4 w-4 text-slate-400" />
            <Input
              type="date"
              value={startDate}
              onChange={(e) => setStartDate(e.target.value)}
              className="h-7 w-36 border-0 px-0 text-xs focus:ring-0"
            />
          </div>
          <Button variant="outline" size="sm" onClick={loadPlans}>
            <RefreshCw className={cn("h-3.5 w-3.5", loading && "animate-spin")} />
            Refresh
          </Button>
        </div>
      </div>

      {error && <ErrorBanner message={error} onRetry={loadPlans} />}

      {loading && plans.length === 0 ? (
        <LoadingState label="Generating baking schedule..." />
      ) : (
        <>
          {/* 4-Day Calendar Selector Cards */}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {plans.map((p) => {
              const isSelected = activePlan?.date === p.date;
              return (
                <button
                  key={p.date}
                  onClick={() => setSelectedDay(p.date)}
                  className={cn(
                    "rounded-xl border p-4 text-left transition-all",
                    isSelected
                      ? "border-indigo-500 bg-indigo-50/40 ring-2 ring-indigo-500/20"
                      : "border-slate-200 bg-white hover:border-slate-300"
                  )}
                >
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-semibold text-slate-900">
                      {formatDateShort(p.date)}
                    </span>
                    {p.over_capacity ? (
                      <Badge className="border-rose-200 bg-rose-50 text-rose-700">
                        Over 4 kg
                      </Badge>
                    ) : (
                      <span className="text-xs font-medium text-indigo-600">
                        {p.utilization_pct}%
                      </span>
                    )}
                  </div>

                  <div className="mt-2 text-xl font-semibold text-slate-900">
                    {toNumber(p.total_cake_kg)} kg{" "}
                    <span className="text-xs font-normal text-slate-400">
                      / {toNumber(p.max_cake_capacity_kg)} kg
                    </span>
                  </div>

                  <div className="mt-2 flex h-1.5 w-full overflow-hidden rounded-full bg-slate-100">
                    <div
                      className="bg-indigo-600"
                      style={{
                        width: `${Math.min(
                          100,
                          (toNumber(p.confirmed_cake_kg) /
                            toNumber(p.max_cake_capacity_kg)) *
                            100
                        )}%`,
                      }}
                    />
                    <div
                      className="bg-amber-400"
                      style={{
                        width: `${Math.min(
                          100,
                          (toNumber(p.provisional_cake_kg) /
                            toNumber(p.max_cake_capacity_kg)) *
                            100
                        )}%`,
                      }}
                    />
                  </div>

                  <div className="mt-2.5 flex flex-wrap gap-2 text-[11px] text-slate-500">
                    {p.brownies_count > 0 && <span>{p.brownies_count} Brownies</span>}
                    {p.cupcakes_count > 0 && <span>{p.cupcakes_count} Cupcakes</span>}
                    {p.cookie_jars_count > 0 && <span>{p.cookie_jars_count} Cookie Jars</span>}
                    {toNumber(p.total_cake_kg) === 0 &&
                      p.brownies_count === 0 &&
                      p.cupcakes_count === 0 &&
                      p.cookie_jars_count === 0 && <span>No orders scheduled</span>}
                  </div>
                </button>
              );
            })}
          </div>

          {/* Selected Day Production Detail */}
          {activePlan && (
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
              {/* Left 2 cols: Production Requirements */}
              <Card className="lg:col-span-2">
                <CardHeader>
                  <div>
                    <CardTitle className="flex items-center gap-2">
                      <ChefHat className="h-4 w-4 text-indigo-600" />
                      Production Plan — {activePlan.day_label}
                    </CardTitle>
                    <p className="text-xs text-slate-500">
                      Available capacity: {toNumber(activePlan.remaining_capacity_kg)} kg
                      • Excess demand:{" "}
                      {toNumber(activePlan.excess_cake_kg) > 0
                        ? `${toNumber(activePlan.excess_cake_kg)} kg`
                        : "0 kg"}{" "}
                      • Utilization: {activePlan.utilization_pct}%
                    </p>
                  </div>
                  {activePlan.over_capacity && (
                    <Badge className="border-rose-200 bg-rose-50 text-rose-700 font-semibold">
                      <AlertTriangle className="h-3.5 w-3.5" /> HIGH PRIORITY: +{toNumber(activePlan.excess_cake_kg)} kg Over Limit
                    </Badge>
                  )}
                </CardHeader>
                <CardContent className="space-y-6">
                  {activePlan.over_capacity && (
                    <div className="flex flex-col justify-between gap-3 rounded-xl border border-rose-300 bg-rose-50 p-4 text-xs text-rose-900 sm:flex-row sm:items-center">
                      <div className="flex items-start gap-2.5">
                        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-rose-600" />
                        <div>
                          <div className="font-semibold text-rose-900">
                            HIGH PRIORITY OVER-CAPACITY WARNING ({activePlan.utilization_pct}%)
                          </div>
                          <p className="mt-0.5 text-rose-800">
                            Confirmed: <strong>{toNumber(activePlan.confirmed_cake_kg)} kg</strong> •
                            Provisional: <strong>{toNumber(activePlan.provisional_cake_kg)} kg</strong> •
                            Total potential: <strong>{toNumber(activePlan.total_cake_kg)} kg</strong> vs{" "}
                            <strong>{toNumber(activePlan.max_cake_capacity_kg)} kg</strong> cap (
                            <strong>+{toNumber(activePlan.excess_cake_kg)} kg excess</strong>).
                            Manage order dates or acceptance in Orders; orders are never auto-modified.
                          </p>
                        </div>
                      </div>
                      <a
                        href="/orders"
                        className="shrink-0 rounded-lg bg-rose-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-rose-700"
                      >
                        Manage Orders
                      </a>
                    </div>
                  )}

                  {toNumber(activePlan.provisional_cake_kg) > 0 && (
                    <div className="flex items-start gap-2.5 rounded-xl border border-amber-200 bg-amber-50 p-3.5 text-xs text-amber-900">
                      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
                      <div>
                        <span className="font-semibold">
                          Provisional Demand Included ({toNumber(activePlan.provisional_cake_kg)} kg):
                        </span>{" "}
                        Unconfirmed orders are shown separately from committed production
                        until the 24-hour notice fulfillment time is confirmed.
                      </div>
                    </div>
                  )}

                  {/* Cakes Section */}
                  <div>
                    <h4 className="mb-3 text-xs font-semibold uppercase tracking-wider text-slate-500">
                      Cake Production (Counts Toward 4 kg Daily Cap)
                    </h4>
                    {activePlan.cake_breakdown.length === 0 ? (
                      <p className="rounded-lg border border-dashed border-slate-200 p-4 text-xs text-slate-400">
                        No cake orders for this date.
                      </p>
                    ) : (
                      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                        <div className="rounded-xl border border-slate-200 p-4">
                          <div className="text-xs font-semibold text-emerald-700">
                            Confirmed Production ({toNumber(activePlan.confirmed_cake_kg)} kg)
                          </div>
                          <div className="mt-2 space-y-1.5 text-sm">
                            {activePlan.confirmed_cake_breakdown.length === 0 ? (
                              <span className="text-xs text-slate-400">None committed yet</span>
                            ) : (
                              activePlan.confirmed_cake_breakdown.map((b) => (
                                <div key={b.label} className="flex justify-between">
                                  <span className="text-slate-700">{b.label}</span>
                                  <span className="font-semibold">{b.kg} kg</span>
                                </div>
                              ))
                            )}
                          </div>
                        </div>

                        <div className="rounded-xl border border-amber-200/80 bg-amber-50/30 p-4">
                          <div className="text-xs font-semibold text-amber-700">
                            Provisional Demand ({toNumber(activePlan.provisional_cake_kg)} kg)
                          </div>
                          <div className="mt-2 space-y-1.5 text-sm">
                            {activePlan.provisional_cake_breakdown.length === 0 ? (
                              <span className="text-xs text-slate-400">No provisional cakes</span>
                            ) : (
                              activePlan.provisional_cake_breakdown.map((b) => (
                                <div key={b.label} className="flex justify-between">
                                  <span className="text-slate-700">{b.label}</span>
                                  <span className="font-semibold">{b.kg} kg</span>
                                </div>
                              ))
                            )}
                          </div>
                        </div>
                      </div>
                    )}
                  </div>

                  {/* Non-Cake Items */}
                  <div>
                    <h4 className="mb-3 text-xs font-semibold uppercase tracking-wider text-slate-500">
                      Pastries &amp; Bakery Add-Ons (Excluded from 4 kg Cake Cap)
                    </h4>
                    <div className="grid grid-cols-3 gap-3">
                      <div className="rounded-xl border border-slate-200 p-3.5 text-center">
                        <div className="text-xs text-slate-500">Brownies</div>
                        <div className="mt-1 text-xl font-semibold text-slate-900">
                          {activePlan.brownies_count}
                        </div>
                        {activePlan.provisional_non_cake.brownies > 0 && (
                          <div className="text-[11px] text-amber-700">
                            ({activePlan.provisional_non_cake.brownies} provisional)
                          </div>
                        )}
                      </div>
                      <div className="rounded-xl border border-slate-200 p-3.5 text-center">
                        <div className="text-xs text-slate-500">Cupcakes</div>
                        <div className="mt-1 text-xl font-semibold text-slate-900">
                          {activePlan.cupcakes_count}
                        </div>
                      </div>
                      <div className="rounded-xl border border-slate-200 p-3.5 text-center">
                        <div className="text-xs text-slate-500">Cookie Jars</div>
                        <div className="mt-1 text-xl font-semibold text-slate-900">
                          {activePlan.cookie_jars_count}
                        </div>
                      </div>
                    </div>
                  </div>
                </CardContent>
              </Card>

              {/* Right col: Deliveries, Pickups & Pending Confirmations */}
              <div className="space-y-4">
                <Card>
                  <CardHeader>
                    <CardTitle className="flex items-center gap-2">
                      <Truck className="h-4 w-4 text-indigo-600" />
                      Deliveries ({activePlan.deliveries.length})
                    </CardTitle>
                  </CardHeader>
                  <CardContent className="space-y-2.5">
                    {activePlan.deliveries.length === 0 ? (
                      <p className="text-xs text-slate-400">No deliveries scheduled.</p>
                    ) : (
                      activePlan.deliveries.map((d) => (
                        <div
                          key={d.order_id}
                          className="rounded-lg border border-slate-100 bg-slate-50/70 p-3 text-xs"
                        >
                          <div className="flex items-center justify-between">
                            <span className="font-semibold text-slate-900">
                              {d.customer_name}
                            </span>
                            <Badge className={getStatusBadgeStyle(d.status)}>
                              {d.status}
                            </Badge>
                          </div>
                          <div className="mt-1 text-slate-600">
                            {d.delivery_address || "Address pending"} •{" "}
                            {d.fulfillment_time || "Time unconfirmed"}
                          </div>
                        </div>
                      ))
                    )}
                  </CardContent>
                </Card>

                <Card>
                  <CardHeader>
                    <CardTitle className="flex items-center gap-2">
                      <Package className="h-4 w-4 text-indigo-600" />
                      Pickups ({activePlan.pickups.length})
                    </CardTitle>
                  </CardHeader>
                  <CardContent className="space-y-2.5">
                    {activePlan.pickups.length === 0 ? (
                      <p className="text-xs text-slate-400">No pickups scheduled.</p>
                    ) : (
                      activePlan.pickups.map((p) => (
                        <div
                          key={p.order_id}
                          className="rounded-lg border border-slate-100 bg-slate-50/70 p-3 text-xs"
                        >
                          <div className="flex items-center justify-between">
                            <span className="font-semibold text-slate-900">
                              {p.customer_name}
                            </span>
                            <Badge className={getStatusBadgeStyle(p.status)}>
                              {p.status}
                            </Badge>
                          </div>
                          <div className="mt-1 text-slate-600">
                            Pickup • {p.fulfillment_time || "Time unconfirmed"}
                          </div>
                        </div>
                      ))
                    )}
                  </CardContent>
                </Card>

                {activePlan.pending_confirmations.length > 0 && (
                  <Card>
                    <CardHeader>
                      <CardTitle className="flex items-center gap-2 text-amber-800">
                        <Clock className="h-4 w-4 text-amber-600" />
                        Pending Confirmations ({activePlan.pending_confirmations.length})
                      </CardTitle>
                    </CardHeader>
                    <CardContent className="space-y-2">
                      {activePlan.pending_confirmations.map((c) => (
                        <div
                          key={c.order_id}
                          className="rounded-lg border border-amber-200 bg-amber-50/60 p-2.5 text-xs text-amber-900"
                        >
                          <strong>{c.customer_name}</strong> ({c.order_code}) —{" "}
                          {c.needs_time_confirmation
                            ? "Needs fulfillment time confirmation"
                            : "Needs clarification"}
                        </div>
                      ))}
                    </CardContent>
                  </Card>
                )}
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
