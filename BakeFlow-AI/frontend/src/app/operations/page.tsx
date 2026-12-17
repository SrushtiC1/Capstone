"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  CalendarClock,
  CheckCircle2,
  Clock,
  FileUp,
  History,
  Play,
  RefreshCw,
  RotateCw,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { api } from "@/lib/api";
import type { DailyOperationRun, DailyOperationsOverview } from "@/lib/types";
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
  CardHeader,
  CardTitle,
  ErrorBanner,
  Input,
  LoadingState,
  Textarea,
} from "@/components/ui/primitives";

const RUN_2_SAME_12_MESSAGES = `09:02 Anjali:
"Hi Meera, 1 kg chocolate truffle for tomorrow evening, pickup. Thanks!"

09:15 Rohit:
"need half kg red velvet eggless + 6 cupcakes, deliver to HSR on fri"

09:40 Farhan:
"Same as last time pls"

10:05 Kavya:
"2 kg choco truffle for my son's bday tmrw, delivery to Jayanagar 4th block. also 12 brownies"

10:30 Sneha:
"Do you do gluten free?"

11:10 Rohit:
"sorry make the cupcakes 12 not 6"

11:45 Imran:
"one and a half kg red velvet, tomorrow, pickup"

12:20 Divya:
"3 cookie jars and 10 cupcakes. Deliver Sat to Koramangala"

13:05 Anjali:
"Meera cancel my order please, plans changed"

14:30 Kiran:
"1 kg chocolate cake today 7pm deliver possible?"

15:00 Divya:
"3 cookie jars and 10 cupcakes. Deliver Sat to Koramangala"

16:10 Kavya:
"Paid 1000 advance on GPay"`;

const UPDATE_3_MESSAGES = `17:00 – Imran:
"Can you make it 2 kg instead?"

17:20 – Neha:
"1 kg choco truffle tomorrow pls, delivery JP Nagar"

17:45 – Rohit:
"Paid full amount"`;

const RUN_3_EVENING_MESSAGES = `Rohit: Please change my cupcakes from 12 to 18.
Kavya: I have paid another 500 on GPay.
New customer: 1 kg chocolate truffle for Sunday pickup.`;

export default function DailyOperationsPage() {
  const [overview, setOverview] = useState<DailyOperationsOverview | null>(null);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [rawText, setRawText] = useState("");
  const [defaultDate, setDefaultDate] = useState("2026-12-16");
  const [sourceLabel, setSourceLabel] = useState("Evening Batch");
  const [activeRun, setActiveRun] = useState<DailyOperationRun | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const loadOverview = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);
      const data = await api.getOperationsOverview();
      setOverview(data);
      if (data.last_run) {
        setActiveRun(data.last_run);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load daily operations");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadOverview();
  }, [loadOverview]);

  const handleProcessBatch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!rawText.trim()) return;
    try {
      setRunning(true);
      setError(null);
      const run = await api.runDailyOperations({
        raw_text: rawText,
        default_date: defaultDate,
        source_label: sourceLabel || "Evening Batch",
        auto_commit: true,
      });
      setActiveRun(run);
      setRawText("");
      await loadOverview();
      setActiveRun(run);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to run batch");
    } finally {
      setRunning(false);
    }
  };

  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      setRunning(true);
      setError(null);
      const run = await api.uploadOperationsFile(file, defaultDate);
      setActiveRun(run);
      await loadOverview();
      setActiveRun(run);
    } catch (err) {
      setError(err instanceof Error ? err.message : "File upload failed");
    } finally {
      setRunning(false);
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  };

  const handleReprocess = async () => {
    try {
      setRunning(true);
      setError(null);
      const run = await api.reprocessMessages();
      setActiveRun(run);
      await loadOverview();
      setActiveRun(run);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Reprocess failed");
    } finally {
      setRunning(false);
    }
  };

  const handleRefreshPlan = async () => {
    try {
      setRunning(true);
      setError(null);
      const run = await api.refreshBusinessPlan();
      setActiveRun(run);
      await loadOverview();
      setActiveRun(run);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Refresh plan failed");
    } finally {
      setRunning(false);
    }
  };

  if (loading && !overview) {
    return <LoadingState label="Loading Daily Operations Engine..." />;
  }

  const displayedRun = activeRun || overview?.last_run || null;
  const schedule = overview?.updated_baking_schedule || displayedRun?.baking_schedule || [];

  return (
    <div className="space-y-6">
      {/* Header & Top Actions */}
      <div className="flex flex-col justify-between gap-4 lg:flex-row lg:items-center">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
            Daily Operations Engine
          </h1>
          <p className="mt-0.5 text-sm text-slate-500">
            Re-runnable evening workflow: paste or upload new WhatsApp messages, deduplicate safely, recalculate bills, and regenerate baking plans.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="outline"
            size="sm"
            onClick={handleReprocess}
            disabled={running}
          >
            <RotateCw className={cn("h-3.5 w-3.5", running && "animate-spin")} />
            Reprocess Messages
          </Button>
          <Button
            variant="outline"
            size="sm"
            onClick={handleRefreshPlan}
            disabled={running}
          >
            <RefreshCw className={cn("h-3.5 w-3.5", running && "animate-spin")} />
            Refresh Business Plan
          </Button>
        </div>
      </div>

      {error && <ErrorBanner message={error} onRetry={loadOverview} />}

      {/* Last Run Status & 8 Required Counters */}
      {displayedRun && (
        <Card className="border-indigo-200/80 bg-white">
          <CardHeader className="bg-indigo-50/40">
            <div className="flex flex-wrap items-center gap-2.5">
              <Badge className="border-indigo-200 bg-indigo-100 text-indigo-800">
                {displayedRun.run_code}
              </Badge>
              <CardTitle>{displayedRun.source_label}</CardTitle>
              <span className="flex items-center gap-1 text-xs text-slate-500">
                <Clock className="h-3.5 w-3.5" />
                Last Processed: {formatDateTime(displayedRun.completed_at)}
              </span>
            </div>
            <div className="flex items-center gap-2 text-xs text-emerald-700 font-medium">
              <ShieldCheck className="h-4 w-4" />
              Idempotent &amp; DB-Persisted
            </div>
          </CardHeader>

          <CardContent className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-8">
            <div className="rounded-xl border border-slate-100 bg-slate-50/70 p-3">
              <div className="text-[11px] text-slate-500">Msgs Received</div>
              <div className="mt-1 text-xl font-semibold text-slate-900">
                {displayedRun.total_messages_received}
              </div>
            </div>
            <div className="rounded-xl border border-slate-100 bg-slate-50/70 p-3">
              <div className="text-[11px] text-slate-500">Newly Processed</div>
              <div className="mt-1 text-xl font-semibold text-indigo-700">
                {displayedRun.newly_processed_messages}
              </div>
            </div>
            <div className="rounded-xl border border-slate-100 bg-slate-50/70 p-3">
              <div className="text-[11px] text-slate-500">Duplicates Skipped</div>
              <div className="mt-1 text-xl font-semibold text-violet-700">
                {displayedRun.duplicate_messages_skipped}
              </div>
            </div>
            <div className="rounded-xl border border-slate-100 bg-slate-50/70 p-3">
              <div className="text-[11px] text-slate-500">Orders Created</div>
              <div className="mt-1 text-xl font-semibold text-emerald-700">
                {displayedRun.orders_created}
              </div>
            </div>
            <div className="rounded-xl border border-slate-100 bg-slate-50/70 p-3">
              <div className="text-[11px] text-slate-500">Orders Updated</div>
              <div className="mt-1 text-xl font-semibold text-blue-700">
                {displayedRun.orders_updated}
              </div>
            </div>
            <div className="rounded-xl border border-slate-100 bg-slate-50/70 p-3">
              <div className="text-[11px] text-slate-500">Orders Cancelled</div>
              <div className="mt-1 text-xl font-semibold text-rose-700">
                {displayedRun.orders_cancelled}
              </div>
            </div>
            <div className="rounded-xl border border-slate-100 bg-slate-50/70 p-3">
              <div className="text-[11px] text-slate-500">Payments Recorded</div>
              <div className="mt-1 text-xl font-semibold text-emerald-700">
                {displayedRun.payments_recorded}
              </div>
            </div>
            <div className="rounded-xl border border-slate-100 bg-slate-50/70 p-3">
              <div className="text-[11px] text-slate-500">Needs Clarification</div>
              <div className="mt-1 text-xl font-semibold text-amber-700">
                {displayedRun.messages_requiring_clarification}
              </div>
            </div>
          </CardContent>
        </Card>
      )}

      {/* Main Split: Evening Batch Input + Live Business Position */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        {/* Left 2 cols: Paste / Upload Evening Messages */}
        <Card className="lg:col-span-2">
          <CardHeader>
            <div>
              <CardTitle className="flex items-center gap-2">
                <Sparkles className="h-4 w-4 text-indigo-600" />
                Run Evening Message Batch
              </CardTitle>
              <p className="text-xs text-slate-500">
                Paste newly received WhatsApp messages (with or without timestamps) or upload a .txt / .json file.
              </p>
            </div>
            <div className="flex items-center gap-2">
              <input
                ref={fileInputRef}
                type="file"
                accept=".txt,.json"
                onChange={handleFileUpload}
                className="hidden"
              />
              <Button
                type="button"
                size="sm"
                variant="outline"
                onClick={() => fileInputRef.current?.click()}
                disabled={running}
              >
                <FileUp className="h-3.5 w-3.5" />
                Upload File
              </Button>
            </div>
          </CardHeader>

          <CardContent className="space-y-4">
            {/* Quick Preset Demo Runs */}
            <div className="flex flex-wrap items-center gap-2 rounded-xl border border-slate-200/80 bg-slate-50/70 p-3">
              <span className="text-xs font-semibold text-slate-600">
                Quick Verification Batches:
              </span>
              <Button
                type="button"
                size="sm"
                variant="secondary"
                onClick={() => {
                  setRawText(RUN_2_SAME_12_MESSAGES);
                  setSourceLabel("Run 2: Re-import 12 Challenge Messages");
                }}
              >
                Load Run 2 (Same 12 Msgs)
              </Button>
              <Button
                type="button"
                size="sm"
                variant="secondary"
                onClick={() => {
                  setRawText(UPDATE_3_MESSAGES);
                  setSourceLabel("Update 3: Imran 2kg + Neha + Rohit Full Payment");
                }}
              >
                Load Update 3 Batch
              </Button>
              <Button
                type="button"
                size="sm"
                variant="secondary"
                onClick={() => {
                  setRawText(RUN_3_EVENING_MESSAGES);
                  setSourceLabel("Run 3: Evening Updates & New Order");
                }}
              >
                Load Evening Demo
              </Button>
            </div>

            <form onSubmit={handleProcessBatch} className="space-y-4">
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">
                    Run Label
                  </label>
                  <Input
                    value={sourceLabel}
                    onChange={(e) => setSourceLabel(e.target.value)}
                    placeholder="e.g. Evening Batch"
                    required
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">
                    Batch Business Date
                  </label>
                  <Input
                    type="date"
                    value={defaultDate}
                    onChange={(e) => setDefaultDate(e.target.value)}
                    required
                  />
                </div>
              </div>

              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">
                  WhatsApp Messages
                </label>
                <Textarea
                  rows={7}
                  value={rawText}
                  onChange={(e) => setRawText(e.target.value)}
                  placeholder={`Rohit: Please change my cupcakes from 12 to 18.\nKavya: I have paid another 500 on GPay.\nNew customer: 1 kg chocolate truffle for Sunday pickup.`}
                  required
                />
              </div>

              <div className="flex items-center justify-between">
                <p className="text-xs text-slate-500">
                  Historical orders and payments are preserved; corrections update matching orders in place.
                </p>
                <Button type="submit" disabled={running || !rawText.trim()}>
                  <Play className="h-4 w-4" />
                  {running ? "Processing..." : "Process New Messages"}
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>

        {/* Right col: Live Financial Position */}
        {overview && (
          <Card>
            <CardHeader>
              <CardTitle>Latest Business Position</CardTitle>
            </CardHeader>
            <CardContent className="space-y-3 text-sm">
              <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-3.5">
                <div className="text-xs text-slate-500">Total Active Order Value</div>
                <div className="mt-1 text-2xl font-semibold text-slate-900">
                  {formatINR(overview.billing_summary.total_active_order_value)}
                </div>
                <div className="mt-1 text-xs text-slate-500">
                  Confirmed: {formatINR(overview.billing_summary.confirmed_revenue)} •
                  Provisional: {formatINR(overview.billing_summary.provisional_order_value)}
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div className="rounded-xl border border-emerald-100 bg-emerald-50/40 p-3">
                  <div className="text-xs text-emerald-700">Total Advance</div>
                  <div className="mt-1 text-lg font-semibold text-emerald-800">
                    {formatINR(overview.billing_summary.total_advance_received)}
                  </div>
                </div>
                <div className="rounded-xl border border-amber-100 bg-amber-50/40 p-3">
                  <div className="text-xs text-amber-700">Outstanding Dues</div>
                  <div className="mt-1 text-lg font-semibold text-amber-800">
                    {formatINR(overview.billing_summary.total_outstanding)}
                  </div>
                </div>
              </div>

              <div className="border-t border-slate-100 pt-3 text-xs text-slate-600 space-y-1">
                <div className="flex justify-between">
                  <span>Lifetime Runs</span>
                  <span className="font-semibold text-slate-900">
                    {overview.lifetime_totals.total_runs}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span>Total Duplicates Blocked</span>
                  <span className="font-semibold text-violet-700">
                    {overview.lifetime_totals.duplicate_messages_skipped}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span>Active Orders (Conf / Prov)</span>
                  <span className="font-semibold text-slate-900">
                    {overview.billing_summary.order_count_confirmed} /{" "}
                    {overview.billing_summary.order_count_provisional}
                  </span>
                </div>
              </div>
            </CardContent>
          </Card>
        )}
      </div>

      {/* Per-Message Processing Summary from Latest/Selected Run */}
      {displayedRun && displayedRun.item_summaries.length > 0 && (
        <Card className="overflow-hidden">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <CheckCircle2 className="h-4 w-4 text-emerald-600" />
              Run Processing Summary — {displayedRun.run_code} ({displayedRun.source_label})
            </CardTitle>
          </CardHeader>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-100 bg-slate-50/80 font-semibold text-slate-500">
                  <th className="px-5 py-3">Customer</th>
                  <th className="px-4 py-3">Message</th>
                  <th className="px-4 py-3">Action</th>
                  <th className="px-4 py-3">Order</th>
                  <th className="px-5 py-3">Decision Detail</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {displayedRun.item_summaries.map((item, idx) => (
                  <tr key={idx} className="hover:bg-slate-50/60">
                    <td className="px-5 py-3 font-semibold text-slate-900">
                      {item.customer_name}
                    </td>
                    <td className="px-4 py-3 max-w-xs truncate text-slate-700">
                      &ldquo;{item.text}&rdquo;
                    </td>
                    <td className="px-4 py-3">
                      <Badge
                        className={getStatusBadgeStyle(
                          item.action_taken === "duplicate_skipped"
                            ? "duplicate_merged"
                            : item.action_taken === "created" || item.action_taken === "updated"
                            ? "Confirmed"
                            : item.action_taken === "cancelled" || item.action_taken === "rejected"
                            ? "Cancelled"
                            : "Pending Confirmation"
                        )}
                      >
                        {item.action_taken.replace(/_/g, " ")}
                      </Badge>
                    </td>
                    <td className="px-4 py-3 font-mono text-slate-600">
                      {item.order_code || "—"}
                    </td>
                    <td className="px-5 py-3 text-slate-600">{item.detail}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {/* Updated Baking Schedule */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <CalendarClock className="h-4 w-4 text-indigo-600" />
            Updated Baking Schedule (All Affected &amp; Upcoming Dates)
          </CardTitle>
        </CardHeader>
        <CardContent className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
          {schedule.map((day) => (
            <div
              key={day.date}
              className="rounded-xl border border-slate-200/80 bg-slate-50/50 p-4 space-y-2"
            >
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold text-slate-900">
                  {formatDateShort(day.date)}
                </span>
                {day.over_capacity ? (
                  <Badge className="border-rose-200 bg-rose-50 text-rose-700">
                    <AlertTriangle className="h-3 w-3" /> Over 4 kg
                  </Badge>
                ) : (
                  <span className="text-xs font-medium text-indigo-600">
                    {day.utilization_pct}%
                  </span>
                )}
              </div>
              <div className="text-lg font-semibold text-slate-900">
                {toNumber(day.total_cake_kg)} / {toNumber(day.max_cake_capacity_kg)} kg
              </div>
              <div className="space-y-1 text-xs text-slate-600">
                {day.cake_breakdown.map((b) => (
                  <div key={b.label} className="flex justify-between">
                    <span>{b.label}</span>
                    <span className="font-medium">{b.kg} kg</span>
                  </div>
                ))}
                {day.brownies_count > 0 && (
                  <div className="flex justify-between">
                    <span>Brownies</span>
                    <span className="font-medium">{day.brownies_count} pcs</span>
                  </div>
                )}
                {day.cupcakes_count > 0 && (
                  <div className="flex justify-between">
                    <span>Cupcakes</span>
                    <span className="font-medium">{day.cupcakes_count} pcs</span>
                  </div>
                )}
                {day.cookie_jars_count > 0 && (
                  <div className="flex justify-between">
                    <span>Cookie Jars</span>
                    <span className="font-medium">{day.cookie_jars_count} jars</span>
                  </div>
                )}
                {toNumber(day.total_cake_kg) === 0 &&
                  day.brownies_count === 0 &&
                  day.cupcakes_count === 0 &&
                  day.cookie_jars_count === 0 && (
                    <span className="text-slate-400">No production scheduled</span>
                  )}
              </div>
            </div>
          ))}
        </CardContent>
      </Card>

      {/* Run History Audit Log */}
      {overview && overview.recent_runs.length > 0 && (
        <Card className="overflow-hidden">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <History className="h-4 w-4 text-indigo-600" />
              Persistent Run History (Click a run to inspect summary)
            </CardTitle>
          </CardHeader>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-100 bg-slate-50/80 font-semibold text-slate-500">
                  <th className="px-5 py-3">Run ID</th>
                  <th className="px-4 py-3">Source</th>
                  <th className="px-4 py-3">Completed</th>
                  <th className="px-3 py-3 text-right">Received</th>
                  <th className="px-3 py-3 text-right">New</th>
                  <th className="px-3 py-3 text-right">Dup Skipped</th>
                  <th className="px-3 py-3 text-right">Created</th>
                  <th className="px-3 py-3 text-right">Updated</th>
                  <th className="px-5 py-3 text-right">Payments</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {overview.recent_runs.map((r) => (
                  <tr
                    key={r.id}
                    onClick={() => setActiveRun(r)}
                    className={cn(
                      "cursor-pointer hover:bg-slate-50",
                      displayedRun?.id === r.id && "bg-indigo-50/50"
                    )}
                  >
                    <td className="px-5 py-3 font-mono font-semibold text-indigo-700">
                      {r.run_code}
                    </td>
                    <td className="px-4 py-3 font-medium text-slate-900">
                      {r.source_label}
                    </td>
                    <td className="px-4 py-3 text-slate-500">
                      {formatDateTime(r.completed_at)}
                    </td>
                    <td className="px-3 py-3 text-right">{r.total_messages_received}</td>
                    <td className="px-3 py-3 text-right font-medium text-indigo-700">
                      {r.newly_processed_messages}
                    </td>
                    <td className="px-3 py-3 text-right text-violet-700">
                      {r.duplicate_messages_skipped}
                    </td>
                    <td className="px-3 py-3 text-right text-emerald-700">
                      {r.orders_created}
                    </td>
                    <td className="px-3 py-3 text-right text-blue-700">
                      {r.orders_updated}
                    </td>
                    <td className="px-5 py-3 text-right text-emerald-700">
                      {r.payments_recorded}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </div>
  );
}
