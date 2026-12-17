"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Eye, RefreshCw, Search, Star, Users } from "lucide-react";
import { api } from "@/lib/api";
import type { CustomerDetail, CustomerSummary } from "@/lib/types";
import { cn, formatDateShort, formatDateTime, formatINR, getStatusBadgeStyle } from "@/lib/utils";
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
  Textarea,
} from "@/components/ui/primitives";

export default function CustomersPage() {
  const [customers, setCustomers] = useState<CustomerSummary[]>([]);
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [detail, setDetail] = useState<CustomerDetail | null>(null);
  const [editPhone, setEditPhone] = useState("");
  const [editAddress, setEditAddress] = useState("");
  const [editNotes, setEditNotes] = useState("");
  const [editRepeat, setEditRepeat] = useState(false);
  const [saving, setSaving] = useState(false);

  const loadCustomers = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);
      const data = await api.getCustomers();
      setCustomers(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load customers");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadCustomers();
  }, [loadCustomers]);

  const openCustomer = async (id: number) => {
    try {
      const d = await api.getCustomer(id);
      setDetail(d);
      setEditPhone(d.phone || "");
      setEditAddress(d.default_address || "");
      setEditNotes(d.notes || "");
      setEditRepeat(d.is_repeat_customer);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load customer detail");
    }
  };

  const handleSaveCustomer = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!detail) return;
    try {
      setSaving(true);
      await api.updateCustomer(detail.id, {
        phone: editPhone || null,
        default_address: editAddress || null,
        notes: editNotes || null,
        is_repeat_customer: editRepeat,
      });
      setDetail(null);
      await loadCustomers();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update customer");
    } finally {
      setSaving(false);
    }
  };

  const filtered = customers.filter((c) =>
    c.name.toLowerCase().includes(search.toLowerCase())
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
            Customers
          </h1>
          <p className="mt-0.5 text-sm text-slate-500">
            Customer profiles, repeat-discount eligibility (10%), spending, and payment history.
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={loadCustomers}>
          <RefreshCw className={cn("h-3.5 w-3.5", loading && "animate-spin")} />
          Refresh
        </Button>
      </div>

      {error && <ErrorBanner message={error} onRetry={loadCustomers} />}

      <Card>
        <CardContent className="p-4">
          <div className="relative max-w-md">
            <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <Input
              placeholder="Search customer by name..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="pl-9"
            />
          </div>
        </CardContent>
      </Card>

      {loading && customers.length === 0 ? (
        <LoadingState label="Loading customers..." />
      ) : filtered.length === 0 ? (
        <EmptyState
          icon={<Users className="h-5 w-5" />}
          title="No customers found"
          description="Customers are automatically added as WhatsApp messages or orders arrive."
        />
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
          {filtered.map((c) => (
            <Card key={c.id} className="flex flex-col justify-between">
              <CardContent className="space-y-3 p-5">
                <div className="flex items-start justify-between">
                  <div>
                    <h3 className="text-base font-semibold text-slate-900">{c.name}</h3>
                    <p className="text-xs text-slate-500">
                      {c.phone || "Phone not provided"} •{" "}
                      {c.default_address || "No saved address"}
                    </p>
                  </div>
                  {c.is_repeat_customer && (
                    <Badge className="border-indigo-200 bg-indigo-50 text-indigo-700">
                      <Star className="h-3 w-3" /> 10% Repeat
                    </Badge>
                  )}
                </div>

                <div className="grid grid-cols-3 gap-2 rounded-xl border border-slate-100 bg-slate-50/70 p-3 text-center">
                  <div>
                    <div className="text-[11px] text-slate-400">Orders</div>
                    <div className="text-sm font-semibold text-slate-900">
                      {c.order_count}
                    </div>
                  </div>
                  <div>
                    <div className="text-[11px] text-slate-400">Spent</div>
                    <div className="text-sm font-semibold text-slate-900">
                      {formatINR(c.total_spending)}
                    </div>
                  </div>
                  <div>
                    <div className="text-[11px] text-slate-400">Due</div>
                    <div className="text-sm font-semibold text-amber-700">
                      {formatINR(c.outstanding_due)}
                    </div>
                  </div>
                </div>

                <div className="flex justify-end">
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => openCustomer(c.id)}
                  >
                    <Eye className="h-3.5 w-3.5" />
                    View History &amp; Edit
                  </Button>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      {/* Customer Detail Modal */}
      <Modal
        open={Boolean(detail)}
        onClose={() => setDetail(null)}
        title={detail?.name || "Customer"}
        subtitle="Order history, payments, and repeat customer settings"
      >
        {detail && (
          <div className="space-y-6">
            <form onSubmit={handleSaveCustomer} className="space-y-3 rounded-xl border border-slate-200 p-4">
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">
                    Phone Number
                  </label>
                  <Input
                    value={editPhone}
                    onChange={(e) => setEditPhone(e.target.value)}
                    placeholder="Not provided yet"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">
                    Default Address
                  </label>
                  <Input
                    value={editAddress}
                    onChange={(e) => setEditAddress(e.target.value)}
                    placeholder="Not provided yet"
                  />
                </div>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">
                  Customer Notes
                </label>
                <Textarea
                  rows={2}
                  value={editNotes}
                  onChange={(e) => setEditNotes(e.target.value)}
                />
              </div>
              <div className="flex items-center justify-between pt-1">
                <label className="flex items-center gap-2 text-xs font-medium text-slate-700">
                  <input
                    type="checkbox"
                    checked={editRepeat}
                    onChange={(e) => setEditRepeat(e.target.checked)}
                  />
                  Eligible for 10% Repeat Customer Discount
                </label>
                <Button type="submit" size="sm" disabled={saving}>
                  {saving ? "Saving..." : "Save Profile"}
                </Button>
              </div>
            </form>

            <div>
              <h4 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-500">
                Orders ({detail.orders.length})
              </h4>
              {detail.orders.length === 0 ? (
                <p className="text-xs text-slate-400">No orders yet.</p>
              ) : (
                <div className="space-y-2">
                  {detail.orders.map((o) => (
                    <div
                      key={o.id}
                      className="flex items-center justify-between rounded-lg border border-slate-100 bg-slate-50 px-3 py-2 text-xs"
                    >
                      <div>
                        <span className="font-mono font-medium text-slate-700">
                          {o.order_code}
                        </span>{" "}
                        • {formatDateShort(o.fulfillment_date)} •{" "}
                        <Badge className={getStatusBadgeStyle(o.status)}>
                          {o.status}
                        </Badge>
                      </div>
                      <div className="font-semibold text-slate-900">
                        {formatINR(o.final_amount)}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div>
              <h4 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-500">
                Payments ({detail.payments.length})
              </h4>
              {detail.payments.length === 0 ? (
                <p className="text-xs text-slate-400">No payments recorded.</p>
              ) : (
                <div className="space-y-2">
                  {detail.payments.map((p) => (
                    <div
                      key={p.id}
                      className="flex items-center justify-between rounded-lg border border-emerald-100 bg-emerald-50/40 px-3 py-2 text-xs"
                    >
                      <span>
                        {p.payment_method} • {formatDateTime(p.payment_date)}
                      </span>
                      <span className="font-semibold text-emerald-700">
                        {formatINR(p.amount)}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
