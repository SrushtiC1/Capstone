"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  MessageSquarePlus,
  RefreshCw,
  Search,
  Sparkles,
  Wrench,
} from "lucide-react";
import { api } from "@/lib/api";
import type { WhatsAppMessage } from "@/lib/types";
import {
  cn,
  formatDateTime,
  getStatusBadgeStyle,
} from "@/lib/utils";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  EmptyState,
  ErrorBanner,
  Input,
  LoadingState,
  Modal,
  Select,
  Textarea,
} from "@/components/ui/primitives";

const SAMPLE_PASTE = `17:15 Priya:
"Hi Meera, 1 kg red velvet eggless for Friday evening delivery to Indiranagar"

17:30 Rohit:
"Paid 500 advance on UPI"`;

const PRODUCTS = [
  "Chocolate Truffle Cake",
  "Red Velvet Cake",
  "Brownie",
  "Cupcake",
  "Cookie Jar",
];

export default function InboxPage() {
  const [messages, setMessages] = useState<WhatsAppMessage[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [statusFilter, setStatusFilter] = useState("");
  const [search, setSearch] = useState("");
  const [expandedId, setExpandedId] = useState<number | null>(null);

  // Add New Messages Modal
  const [importOpen, setImportOpen] = useState(false);
  const [importMode, setImportMode] = useState<"bulk" | "single">("bulk");
  const [rawText, setRawText] = useState("");
  const [defaultDate, setDefaultDate] = useState("2026-12-16");
  const [singleName, setSingleName] = useState("");
  const [singleTimestamp, setSingleTimestamp] = useState("2026-12-16T17:15");
  const [singleText, setSingleText] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [importNotice, setImportNotice] = useState<string | null>(null);

  // Editable Manual Review Modal
  const [reviewMsg, setReviewMsg] = useState<WhatsAppMessage | null>(null);
  const [reviewItems, setReviewItems] = useState<
    Array<{ product_name: string; quantity: number; eggless: boolean }>
  >([{ product_name: "Chocolate Truffle Cake", quantity: 1, eggless: false }]);
  const [reviewDate, setReviewDate] = useState("2026-12-18");
  const [reviewTime, setReviewTime] = useState("18:00");
  const [reviewType, setReviewType] = useState<"delivery" | "pickup">("delivery");
  const [reviewAddress, setReviewAddress] = useState("");
  const [reviewNotes, setReviewNotes] = useState("");

  const loadMessages = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);
      const data = await api.getMessages(
        statusFilter || undefined,
        search || undefined
      );
      setMessages(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load messages");
    } finally {
      setLoading(false);
    }
  }, [statusFilter, search]);

  useEffect(() => {
    loadMessages();
  }, [loadMessages]);

  const handleImportSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      setSubmitting(true);
      setError(null);
      if (importMode === "bulk") {
        const res = await api.importMessagesText(rawText, defaultDate, true);
        setImportNotice(
          `Processed ${res.processed_count} message(s) chronologically and updated orders, billing, and baking schedule.`
        );
        setRawText("");
      } else {
        const res = await api.processMessages(
          [
            {
              customer_name: singleName,
              timestamp: singleTimestamp,
              text: singleText,
            },
          ],
          true
        );
        setImportNotice(
          `Processed message for ${singleName} (${res.results[0]?.intent || "done"}).`
        );
        setSingleName("");
        setSingleText("");
      }
      setImportOpen(false);
      await loadMessages();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to process messages");
    } finally {
      setSubmitting(false);
    }
  };

  const openReviewModal = (msg: WhatsAppMessage) => {
    setReviewMsg(msg);
    setReviewItems([{ product_name: "Chocolate Truffle Cake", quantity: 1, eggless: false }]);
    setReviewDate("2026-12-18");
    setReviewTime("18:00");
    setReviewType("delivery");
    setReviewAddress("");
    setReviewNotes(`Resolved from message #${msg.id}`);
  };

  const handleResolveSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!reviewMsg) return;
    try {
      setSubmitting(true);
      setError(null);
      await api.resolveMessage(reviewMsg.id, {
        customer_name: reviewMsg.customer_name,
        items: reviewItems,
        fulfillment_date: reviewDate,
        fulfillment_time: reviewTime || null,
        fulfillment_type: reviewType,
        delivery_address: reviewType === "delivery" ? reviewAddress || null : null,
        notes: reviewNotes || null,
      });
      setReviewMsg(null);
      setImportNotice(`Manually resolved and committed order for ${reviewMsg.customer_name}.`);
      await loadMessages();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to resolve message");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
            WhatsApp Inbox &amp; AI Extraction
          </h1>
          <p className="mt-0.5 text-sm text-slate-500">
            Paste customer WhatsApp conversations, inspect structured JSON extraction, and review uncertain messages.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Button variant="outline" size="sm" onClick={loadMessages}>
            <RefreshCw className={cn("h-3.5 w-3.5", loading && "animate-spin")} />
            Refresh
          </Button>
          <Button onClick={() => setImportOpen(true)}>
            <MessageSquarePlus className="h-4 w-4" />
            Add New Messages
          </Button>
        </div>
      </div>

      {importNotice && (
        <div className="flex items-center justify-between rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
          <div className="flex items-center gap-2">
            <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />
            <span>{importNotice}</span>
          </div>
          <button
            onClick={() => setImportNotice(null)}
            className="text-xs font-medium text-emerald-700 hover:underline"
          >
            Dismiss
          </button>
        </div>
      )}

      {error && <ErrorBanner message={error} onRetry={loadMessages} />}

      {/* Filter Bar */}
      <Card>
        <CardContent className="flex flex-col gap-3 p-4 sm:flex-row sm:items-center">
          <div className="relative flex-1">
            <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <Input
              placeholder="Search customer name..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="pl-9"
            />
          </div>
          <Select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="sm:w-56"
          >
            <option value="">All Processing Statuses</option>
            <option value="processed">Processed</option>
            <option value="pending_clarification">Pending Clarification</option>
            <option value="needs_review">Needs Review</option>
            <option value="duplicate_merged">Duplicate Merged</option>
            <option value="ignored_inquiry">Inquiry Only</option>
            <option value="rejected">Rejected</option>
          </Select>
        </CardContent>
      </Card>

      {/* Messages List */}
      {loading && messages.length === 0 ? (
        <LoadingState label="Loading WhatsApp inbox..." />
      ) : messages.length === 0 ? (
        <EmptyState
          icon={<MessageSquarePlus className="h-5 w-5" />}
          title="No messages found"
          description="Paste WhatsApp messages to extract orders, payments, modifications, and reply drafts."
          action={
            <Button onClick={() => setImportOpen(true)}>Add New Messages</Button>
          }
        />
      ) : (
        <div className="space-y-3">
          {messages.map((msg) => {
            const expanded = expandedId === msg.id;
            const needsManualReview =
              msg.processing_status === "pending_clarification" ||
              msg.processing_status === "needs_review";
            return (
              <Card key={msg.id} className="overflow-hidden">
                <div className="p-4 sm:p-5">
                  <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-start">
                    <div className="space-y-1.5">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-sm font-semibold text-slate-900">
                          {msg.customer_name}
                        </span>
                        <span className="text-xs text-slate-400">
                          {formatDateTime(msg.message_timestamp)}
                        </span>
                        <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[11px] text-slate-500">
                          {msg.external_message_id}
                        </span>
                        <Badge className={getStatusBadgeStyle(msg.processing_status)}>
                          {msg.processing_status.replace(/_/g, " ")}
                        </Badge>
                        <Badge className="border-slate-200 bg-slate-50 text-slate-700">
                          {msg.intent.replace(/_/g, " ")}
                        </Badge>
                        {msg.linked_order_code && (
                          <Badge className="border-indigo-200 bg-indigo-50 text-indigo-700">
                            {msg.linked_order_code}
                          </Badge>
                        )}
                      </div>

                      <p className="rounded-lg border border-slate-100 bg-slate-50/70 px-3 py-2 text-sm text-slate-800">
                        &ldquo;{msg.original_text}&rdquo;
                      </p>

                      <div className="flex flex-wrap items-center gap-2 text-xs text-slate-600">
                        <Sparkles className="h-3.5 w-3.5 text-indigo-500" />
                        <span>{msg.ai_explanation}</span>
                        <span className="text-slate-400">
                          • Confidence: {Math.round(msg.confidence * 100)}% ({msg.ai_provider})
                        </span>
                      </div>
                    </div>

                    <div className="flex shrink-0 items-center gap-2">
                      {needsManualReview && !msg.linked_order_id && (
                        <Button
                          size="sm"
                          variant="primary"
                          onClick={() => openReviewModal(msg)}
                        >
                          <Wrench className="h-3.5 w-3.5" />
                          Review &amp; Commit
                        </Button>
                      )}
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => setExpandedId(expanded ? null : msg.id)}
                      >
                        {expanded ? (
                          <>
                            Hide JSON <ChevronUp className="h-3.5 w-3.5" />
                          </>
                        ) : (
                          <>
                            View JSON <ChevronDown className="h-3.5 w-3.5" />
                          </>
                        )}
                      </Button>
                    </div>
                  </div>

                  {expanded && (
                    <div className="mt-4 rounded-xl border border-slate-200 bg-slate-950 p-4 text-xs text-slate-100">
                      <div className="mb-2 flex items-center justify-between text-[11px] uppercase tracking-wider text-slate-400">
                        <span>Structured Extraction JSON</span>
                        <span>ID #{msg.id}</span>
                      </div>
                      <pre className="overflow-x-auto font-mono leading-relaxed">
                        {JSON.stringify(msg.extracted_json, null, 2)}
                      </pre>
                    </div>
                  )}
                </div>
              </Card>
            );
          })}
        </div>
      )}

      {/* Add New Messages Modal */}
      <Modal
        open={importOpen}
        onClose={() => setImportOpen(false)}
        title="Add New WhatsApp Messages"
        subtitle="New messages are processed idempotently and chronologically without overwriting existing orders."
      >
        <div className="mb-4 flex gap-2 border-b border-slate-100 pb-3">
          <Button
            type="button"
            size="sm"
            variant={importMode === "bulk" ? "primary" : "outline"}
            onClick={() => setImportMode("bulk")}
          >
            Paste Multi-Message Transcript
          </Button>
          <Button
            type="button"
            size="sm"
            variant={importMode === "single" ? "primary" : "outline"}
            onClick={() => setImportMode("single")}
          >
            Single Message Entry
          </Button>
        </div>

        <form onSubmit={handleImportSubmit} className="space-y-4">
          {importMode === "bulk" ? (
            <>
              <div className="flex items-center justify-between gap-4">
                <div className="w-48">
                  <label className="mb-1 block text-xs font-medium text-slate-700">
                    Message Date (for HH:MM lines)
                  </label>
                  <Input
                    type="date"
                    value={defaultDate}
                    onChange={(e) => setDefaultDate(e.target.value)}
                    required
                  />
                </div>
                <Button
                  type="button"
                  size="sm"
                  variant="secondary"
                  onClick={() => setRawText(SAMPLE_PASTE)}
                >
                  Load Sample Transcript
                </Button>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">
                  WhatsApp Messages
                </label>
                <Textarea
                  rows={8}
                  placeholder={`09:15 Rohit:\n"need half kg red velvet eggless + 6 cupcakes, deliver to HSR on fri"`}
                  value={rawText}
                  onChange={(e) => setRawText(e.target.value)}
                  required
                />
              </div>
            </>
          ) : (
            <div className="space-y-3">
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">
                    Customer Name
                  </label>
                  <Input
                    value={singleName}
                    onChange={(e) => setSingleName(e.target.value)}
                    placeholder="e.g. Priya"
                    required
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">
                    Timestamp
                  </label>
                  <Input
                    type="datetime-local"
                    value={singleTimestamp}
                    onChange={(e) => setSingleTimestamp(e.target.value)}
                    required
                  />
                </div>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">
                  WhatsApp Message
                </label>
                <Textarea
                  rows={4}
                  value={singleText}
                  onChange={(e) => setSingleText(e.target.value)}
                  placeholder="e.g. 1 kg chocolate truffle eggless for Friday evening pickup"
                  required
                />
              </div>
            </div>
          )}

          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="outline" onClick={() => setImportOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" disabled={submitting}>
              {submitting ? "Processing..." : "Run AI Extraction & Save"}
            </Button>
          </div>
        </form>
      </Modal>

      {/* Editable Manual Review Modal */}
      <Modal
        open={Boolean(reviewMsg)}
        onClose={() => setReviewMsg(null)}
        title={`Review & Commit Order — ${reviewMsg?.customer_name || ""}`}
        subtitle="Confirm exact products, quantities, and fulfillment details before creating the order."
      >
        {reviewMsg && (
          <form onSubmit={handleResolveSubmit} className="space-y-4">
            <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
              <div className="flex items-center gap-1.5 font-semibold">
                <AlertCircle className="h-3.5 w-3.5" /> Original WhatsApp Message
              </div>
              <p className="mt-1">&ldquo;{reviewMsg.original_text}&rdquo;</p>
            </div>

            <div className="space-y-2">
              <div className="flex items-center justify-between">
                <label className="text-xs font-semibold text-slate-700">Order Items</label>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  onClick={() =>
                    setReviewItems([
                      ...reviewItems,
                      { product_name: "Brownie", quantity: 6, eggless: false },
                    ])
                  }
                >
                  + Add Item
                </Button>
              </div>

              {reviewItems.map((item, idx) => (
                <div
                  key={idx}
                  className="grid grid-cols-12 items-center gap-2 rounded-lg border border-slate-200 p-2"
                >
                  <div className="col-span-5">
                    <Select
                      value={item.product_name}
                      onChange={(e) => {
                        const copy = [...reviewItems];
                        copy[idx].product_name = e.target.value;
                        setReviewItems(copy);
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
                        const copy = [...reviewItems];
                        copy[idx].quantity = parseFloat(e.target.value) || 0.5;
                        setReviewItems(copy);
                      }}
                    />
                  </div>
                  <label className="col-span-3 flex items-center gap-1.5 text-xs text-slate-700">
                    <input
                      type="checkbox"
                      checked={item.eggless}
                      onChange={(e) => {
                        const copy = [...reviewItems];
                        copy[idx].eggless = e.target.checked;
                        setReviewItems(copy);
                      }}
                    />
                    Eggless
                  </label>
                  <div className="col-span-1 text-right">
                    {reviewItems.length > 1 && (
                      <button
                        type="button"
                        onClick={() =>
                          setReviewItems(reviewItems.filter((_, i) => i !== idx))
                        }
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
                  value={reviewDate}
                  onChange={(e) => setReviewDate(e.target.value)}
                  required
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">
                  Time (optional)
                </label>
                <Input
                  type="time"
                  value={reviewTime}
                  onChange={(e) => setReviewTime(e.target.value)}
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">
                  Fulfillment Type
                </label>
                <Select
                  value={reviewType}
                  onChange={(e) =>
                    setReviewType(e.target.value as "delivery" | "pickup")
                  }
                >
                  <option value="delivery">Delivery</option>
                  <option value="pickup">Pickup</option>
                </Select>
              </div>
            </div>

            {reviewType === "delivery" && (
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">
                  Delivery Address
                </label>
                <Input
                  value={reviewAddress}
                  onChange={(e) => setReviewAddress(e.target.value)}
                  placeholder="e.g. Indiranagar 100ft Road"
                />
              </div>
            )}

            <div className="flex justify-end gap-2 pt-2">
              <Button type="button" variant="outline" onClick={() => setReviewMsg(null)}>
                Cancel
              </Button>
              <Button type="submit" disabled={submitting}>
                {submitting ? "Saving..." : "Commit Order"}
              </Button>
            </div>
          </form>
        )}
      </Modal>
    </div>
  );
}
