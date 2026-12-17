"use client";

import React, { useCallback, useEffect, useState } from "react";
import { CheckCircle2, RefreshCw, RotateCcw, Settings2, ShieldCheck } from "lucide-react";
import { api } from "@/lib/api";
import type { SystemSettings } from "@/lib/types";
import { cn, formatINR } from "@/lib/utils";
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
} from "@/components/ui/primitives";

export default function SettingsPage() {
  const [settings, setSettings] = useState<SystemSettings | null>(null);
  const [ruleEdits, setRuleEdits] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [resetOpen, setResetOpen] = useState(false);
  const [resetting, setResetting] = useState(false);

  const loadSettings = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);
      const data = await api.getSettings();
      setSettings(data);
      const edits: Record<string, string> = {};
      for (const r of data.rules) {
        edits[r.key] = r.value;
      }
      setRuleEdits(edits);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load settings");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadSettings();
  }, [loadSettings]);

  const handleSaveRule = async (key: string) => {
    try {
      setError(null);
      await api.updateRule(key, ruleEdits[key] || "");
      setNotice(`Updated rule '${key}'.`);
      await loadSettings();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update rule");
    }
  };

  const handleResetDemo = async () => {
    try {
      setResetting(true);
      setError(null);
      const res = await api.resetDemoData();
      setResetOpen(false);
      setNotice(res.message);
      await loadSettings();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Reset failed");
    } finally {
      setResetting(false);
    }
  };

  if (loading && !settings) {
    return <LoadingState label="Loading settings..." />;
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
            Settings &amp; Business Rules
          </h1>
          <p className="mt-0.5 text-sm text-slate-500">
            AI provider configuration, product catalog pricing, business rule thresholds, and demo dataset reset.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Button variant="outline" size="sm" onClick={loadSettings}>
            <RefreshCw className={cn("h-3.5 w-3.5", loading && "animate-spin")} />
            Refresh
          </Button>
          <Button variant="danger" size="sm" onClick={() => setResetOpen(true)}>
            <RotateCcw className="h-3.5 w-3.5" />
            Reset Demo Data
          </Button>
        </div>
      </div>

      {notice && (
        <div className="flex items-center justify-between rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
          <span className="flex items-center gap-2">
            <CheckCircle2 className="h-4 w-4 text-emerald-600" />
            {notice}
          </span>
          <button
            onClick={() => setNotice(null)}
            className="text-xs font-medium text-emerald-700 hover:underline"
          >
            Dismiss
          </button>
        </div>
      )}

      {error && <ErrorBanner message={error} onRetry={loadSettings} />}

      {settings && (
        <>
          {/* AI Provider Status */}
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <ShieldCheck className="h-4 w-4 text-indigo-600" />
                AI Extraction Provider Status
              </CardTitle>
            </CardHeader>
            <CardContent className="grid grid-cols-1 gap-4 sm:grid-cols-3">
              <div className="rounded-xl border border-slate-200 p-4">
                <div className="text-xs text-slate-500">Active Engine</div>
                <div className="mt-1 text-base font-semibold text-slate-900">
                  {settings.ai_provider_active === "fallback" ||
                  settings.ai_provider_active === "rule_fallback"
                    ? "Deterministic Rule Parser"
                    : settings.ai_provider_active.toUpperCase()}
                </div>
                <p className="mt-1 text-xs text-slate-500">
                  Configured mode: {settings.ai_provider_configured}
                </p>
              </div>
              <div className="rounded-xl border border-slate-200 p-4">
                <div className="text-xs text-slate-500">Gemini API</div>
                <div className="mt-1">
                  <Badge
                    className={
                      settings.gemini_configured
                        ? "border-emerald-200 bg-emerald-50 text-emerald-700"
                        : "border-slate-200 bg-slate-50 text-slate-600"
                    }
                  >
                    {settings.gemini_configured ? "Key Configured" : "Not Configured (Fallback Active)"}
                  </Badge>
                </div>
              </div>
              <div className="rounded-xl border border-slate-200 p-4">
                <div className="text-xs text-slate-500">OpenAI API</div>
                <div className="mt-1">
                  <Badge
                    className={
                      settings.openai_configured
                        ? "border-emerald-200 bg-emerald-50 text-emerald-700"
                        : "border-slate-200 bg-slate-50 text-slate-600"
                    }
                  >
                    {settings.openai_configured ? "Key Configured" : "Not Configured (Fallback Active)"}
                  </Badge>
                </div>
              </div>
            </CardContent>
          </Card>

          {/* Product Pricing Catalog */}
          <Card className="overflow-hidden">
            <CardHeader>
              <CardTitle>Product Catalog &amp; Pricing</CardTitle>
            </CardHeader>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b border-slate-100 bg-slate-50/80 text-xs font-semibold text-slate-500">
                    <th className="px-5 py-3">Product</th>
                    <th className="px-4 py-3">Category</th>
                    <th className="px-4 py-3">Unit</th>
                    <th className="px-4 py-3 text-right">Base Price</th>
                    <th className="px-4 py-3 text-right">Eggless Surcharge</th>
                    <th className="px-5 py-3">Special Rule</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {settings.products.map((p) => (
                    <tr key={p.id}>
                      <td className="px-5 py-3 font-medium text-slate-900">{p.name}</td>
                      <td className="px-4 py-3 capitalize text-slate-500">{p.category}</td>
                      <td className="px-4 py-3 text-slate-600">{p.unit}</td>
                      <td className="px-4 py-3 text-right font-medium">
                        {formatINR(p.base_price)}/{p.unit === "kg" ? "kg" : "pc"}
                      </td>
                      <td className="px-4 py-3 text-right text-slate-600">
                        {Number(p.eggless_surcharge_per_unit) > 0
                          ? `+${formatINR(p.eggless_surcharge_per_unit)}/kg`
                          : "—"}
                      </td>
                      <td className="px-5 py-3 text-xs text-slate-500">
                        {p.is_cake
                          ? `0.5 kg increments • Counts toward 4 kg cap`
                          : p.box_size
                          ? `Box of ${p.box_size} = ${formatINR(p.box_price)} (auto-optimized)`
                          : "Whole units"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>

          {/* Business Rules */}
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Settings2 className="h-4 w-4 text-indigo-600" />
                Active Business Rules
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-3">
              {settings.rules.map((r) => (
                <div
                  key={r.id}
                  className="flex flex-col justify-between gap-3 rounded-xl border border-slate-100 bg-slate-50/50 p-3.5 sm:flex-row sm:items-center"
                >
                  <div>
                    <div className="font-mono text-xs font-semibold text-slate-800">
                      {r.key}
                    </div>
                    <p className="text-xs text-slate-500">{r.description}</p>
                  </div>
                  <div className="flex items-center gap-2">
                    <Input
                      value={ruleEdits[r.key] ?? r.value}
                      onChange={(e) =>
                        setRuleEdits({ ...ruleEdits, [r.key]: e.target.value })
                      }
                      className="w-36"
                    />
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => handleSaveRule(r.key)}
                    >
                      Save
                    </Button>
                  </div>
                </div>
              ))}
            </CardContent>
          </Card>
        </>
      )}

      {/* Reset Confirmation Modal */}
      <Modal
        open={resetOpen}
        onClose={() => setResetOpen(false)}
        title="Reset Demo Dataset?"
        subtitle="This will clear custom edits/messages and restore the initial 12 WhatsApp challenge messages."
        maxWidth="max-w-md"
      >
        <div className="space-y-4">
          <p className="text-sm text-slate-600">
            Use this anytime to re-verify the baseline challenge calculations (₹6,178 active
            orders, ₹1,000 GPay advance, 3.5 kg Thursday cake plan).
          </p>
          <div className="flex justify-end gap-2">
            <Button variant="outline" onClick={() => setResetOpen(false)}>
              Cancel
            </Button>
            <Button variant="danger" onClick={handleResetDemo} disabled={resetting}>
              {resetting ? "Resetting..." : "Confirm Reset"}
            </Button>
          </div>
        </div>
      </Modal>
    </div>
  );
}
