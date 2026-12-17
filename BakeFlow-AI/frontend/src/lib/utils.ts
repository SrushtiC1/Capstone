import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function toNumber(val: number | string | null | undefined): number {
  if (val === null || val === undefined) return 0;
  const n = typeof val === "string" ? parseFloat(val) : val;
  return Number.isFinite(n) ? n : 0;
}

export function formatINR(val: number | string | null | undefined): string {
  const num = toNumber(val);
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    minimumFractionDigits: num % 1 === 0 ? 0 : 2,
    maximumFractionDigits: 2,
  }).format(num);
}

export function formatDateShort(dateStr?: string | null): string {
  if (!dateStr) return "Unscheduled";
  const d = new Date(dateStr.includes("T") ? dateStr : `${dateStr}T00:00:00`);
  if (Number.isNaN(d.getTime())) return dateStr;
  return d.toLocaleDateString("en-IN", {
    weekday: "short",
    day: "numeric",
    month: "short",
  });
}

export function formatDateTime(tsStr?: string | null): string {
  if (!tsStr) return "—";
  const d = new Date(tsStr);
  if (Number.isNaN(d.getTime())) return tsStr;
  return d.toLocaleString("en-IN", {
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function formatTimeOnly(tsStr?: string | null): string {
  if (!tsStr) return "";
  const d = new Date(tsStr);
  if (Number.isNaN(d.getTime())) return tsStr;
  return d.toLocaleTimeString("en-IN", {
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function getStatusBadgeStyle(status: string): string {
  switch (status) {
    case "Confirmed":
      return "bg-emerald-50 text-emerald-700 border-emerald-200";
    case "Pending Confirmation":
    case "pending_clarification":
    case "needs_review":
      return "bg-amber-50 text-amber-700 border-amber-200";
    case "Preparing":
      return "bg-indigo-50 text-indigo-700 border-indigo-200";
    case "Ready":
      return "bg-sky-50 text-sky-700 border-sky-200";
    case "Delivered":
    case "processed":
    case "replied":
      return "bg-slate-100 text-slate-700 border-slate-200";
    case "Cancelled":
    case "Rejected":
    case "rejected":
      return "bg-rose-50 text-rose-700 border-rose-200";
    case "duplicate_merged":
      return "bg-violet-50 text-violet-700 border-violet-200";
    case "ignored_inquiry":
      return "bg-blue-50 text-blue-700 border-blue-200";
    default:
      return "bg-slate-100 text-slate-700 border-slate-200";
  }
}
