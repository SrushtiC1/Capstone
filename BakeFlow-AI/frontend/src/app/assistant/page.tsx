"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  Check,
  CheckCircle2,
  Copy,
  MessageSquare,
  RefreshCw,
  Save,
  Sparkles,
} from "lucide-react";
import { api } from "@/lib/api";
import type { ReplyDraft } from "@/lib/types";
import { cn, getStatusBadgeStyle } from "@/lib/utils";
import {
  Badge,
  Button,
  Card,
  CardContent,
  EmptyState,
  ErrorBanner,
  LoadingState,
  Select,
  Textarea,
} from "@/components/ui/primitives";

export default function AssistantPage() {
  const [replies, setReplies] = useState<ReplyDraft[]>([]);
  const [statusFilter, setStatusFilter] = useState("pending");
  const [draftTexts, setDraftTexts] = useState<Record<number, string>>({});
  const [copiedId, setCopiedId] = useState<number | null>(null);
  const [savedId, setSavedId] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadReplies = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);
      const data = await api.getReplies(statusFilter);
      setReplies(data);
      const map: Record<number, string> = {};
      for (const r of data) {
        map[r.id] = r.edited_reply || r.suggested_reply;
      }
      setDraftTexts(map);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load reply drafts");
    } finally {
      setLoading(false);
    }
  }, [statusFilter]);

  useEffect(() => {
    loadReplies();
  }, [loadReplies]);

  const handleCopy = async (id: number) => {
    const text = draftTexts[id] || "";
    await navigator.clipboard.writeText(text);
    setCopiedId(id);
    setTimeout(() => setCopiedId(null), 1500);
  };

  const handleSaveEdit = async (id: number) => {
    try {
      await api.updateReplyText(id, draftTexts[id] || "");
      setSavedId(id);
      setTimeout(() => setSavedId(null), 1500);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save draft");
    }
  };

  const handleMarkReplied = async (id: number) => {
    try {
      await api.markReplied(id, draftTexts[id]);
      await loadReplies();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to mark replied");
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
            AI Assistant &amp; WhatsApp Reply Queue
          </h1>
          <p className="mt-0.5 text-sm text-slate-500">
            Review, edit, and copy friendly WhatsApp drafts. Drafts are never auto-sent without your approval.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <Select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="w-44"
          >
            <option value="pending">Pending Replies</option>
            <option value="replied">Already Replied</option>
            <option value="all">All Drafts</option>
          </Select>
          <Button variant="outline" size="sm" onClick={loadReplies}>
            <RefreshCw className={cn("h-3.5 w-3.5", loading && "animate-spin")} />
            Refresh
          </Button>
        </div>
      </div>

      {error && <ErrorBanner message={error} onRetry={loadReplies} />}

      {loading && replies.length === 0 ? (
        <LoadingState label="Generating customer reply queue..." />
      ) : replies.length === 0 ? (
        <EmptyState
          icon={<MessageSquare className="h-5 w-5" />}
          title="Reply queue is clear"
          description="No pending WhatsApp replies in this view."
        />
      ) : (
        <div className="space-y-4">
          {replies.map((reply) => {
            const textVal = draftTexts[reply.id] ?? (reply.edited_reply || reply.suggested_reply);
            return (
              <Card key={reply.id}>
                <CardContent className="space-y-4 p-5">
                  <div className="flex flex-col justify-between gap-2 sm:flex-row sm:items-center">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-base font-semibold text-slate-900">
                        {reply.customer_name}
                      </span>
                      <Badge className="border-indigo-200 bg-indigo-50 text-indigo-700">
                        <Sparkles className="h-3 w-3" />
                        {reply.scenario.replace(/_/g, " ")}
                      </Badge>
                      {reply.order_code && (
                        <Badge className="border-slate-200 bg-slate-50 text-slate-700">
                          {reply.order_code}
                        </Badge>
                      )}
                      <Badge className={getStatusBadgeStyle(reply.status)}>
                        {reply.status}
                      </Badge>
                    </div>
                  </div>

                  <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                    <div className="space-y-2 rounded-xl border border-slate-100 bg-slate-50/70 p-3.5 text-xs">
                      <div className="font-semibold uppercase tracking-wider text-slate-500">
                        Original Message
                      </div>
                      <p className="text-sm text-slate-800">
                        &ldquo;{reply.original_message}&rdquo;
                      </p>
                      <div className="pt-1 font-semibold uppercase tracking-wider text-slate-500">
                        Why a Response is Needed
                      </div>
                      <p className="text-slate-600">{reply.reason}</p>
                    </div>

                    <div className="space-y-2">
                      <div className="flex items-center justify-between">
                        <label className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                          Suggested WhatsApp Reply (Editable)
                        </label>
                        {savedId === reply.id && (
                          <span className="text-xs font-medium text-emerald-600">
                            Saved!
                          </span>
                        )}
                      </div>
                      <Textarea
                        rows={4}
                        value={textVal}
                        onChange={(e) =>
                          setDraftTexts({ ...draftTexts, [reply.id]: e.target.value })
                        }
                        disabled={reply.status === "replied"}
                      />
                      <div className="flex flex-wrap justify-end gap-2">
                        {reply.status === "pending" && (
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => handleSaveEdit(reply.id)}
                          >
                            <Save className="h-3.5 w-3.5" />
                            Save Edit
                          </Button>
                        )}
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => handleCopy(reply.id)}
                        >
                          {copiedId === reply.id ? (
                            <Check className="h-3.5 w-3.5 text-emerald-600" />
                          ) : (
                            <Copy className="h-3.5 w-3.5" />
                          )}
                          {copiedId === reply.id ? "Copied" : "Copy Reply"}
                        </Button>
                        {reply.status === "pending" && (
                          <Button
                            size="sm"
                            variant="primary"
                            onClick={() => handleMarkReplied(reply.id)}
                          >
                            <CheckCircle2 className="h-3.5 w-3.5" />
                            Mark as Replied
                          </Button>
                        )}
                      </div>
                    </div>
                  </div>
                </CardContent>
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}
