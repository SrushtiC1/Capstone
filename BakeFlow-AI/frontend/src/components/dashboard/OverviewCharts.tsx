"use client";

import React from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { formatDateShort, formatINR } from "@/lib/utils";

const STATUS_COLORS: Record<string, string> = {
  Confirmed: "#10B981",
  "Pending Confirmation": "#F59E0B",
  Preparing: "#6366F1",
  Ready: "#0EA5E9",
  Delivered: "#64748B",
  Cancelled: "#F43F5E",
  Rejected: "#E11D48",
};

export function RevenueByDateChart({
  data,
}: {
  data: Array<{
    date: string;
    confirmed_revenue: number;
    provisional_revenue: number;
    total_revenue: number;
    orders: number;
  }>;
}) {
  if (!data.length) {
    return (
      <div className="flex h-60 items-center justify-center text-xs text-slate-400">
        No active order revenue in selected date range.
      </div>
    );
  }

  const formatted = data.map((d) => ({
    ...d,
    label: formatDateShort(d.date),
  }));

  return (
    <div className="h-64 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={formatted} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
          <XAxis
            dataKey="label"
            tick={{ fill: "#64748B", fontSize: 12 }}
            axisLine={false}
            tickLine={false}
          />
          <YAxis
            tick={{ fill: "#64748B", fontSize: 12 }}
            axisLine={false}
            tickLine={false}
            tickFormatter={(v) => `₹${v}`}
          />
          <Tooltip
            cursor={{ fill: "#F1F5F9" }}
            formatter={(value: number, name: string) => [
              formatINR(value),
              name === "confirmed_revenue" ? "Confirmed" : "Provisional",
            ]}
            contentStyle={{
              borderRadius: "10px",
              border: "1px solid #E2E8F0",
              boxShadow: "0 4px 12px rgba(15,23,42,0.06)",
              fontSize: "12px",
            }}
          />
          <Bar
            dataKey="confirmed_revenue"
            stackId="rev"
            fill="#4F46E5"
            radius={[0, 0, 0, 0]}
            name="confirmed_revenue"
          />
          <Bar
            dataKey="provisional_revenue"
            stackId="rev"
            fill="#F59E0B"
            radius={[6, 6, 0, 0]}
            name="provisional_revenue"
          />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

export function OrdersStatusChart({
  data,
}: {
  data: Array<{ status: string; count: number }>;
}) {
  if (!data.length) {
    return (
      <div className="flex h-60 items-center justify-center text-xs text-slate-400">
        No orders recorded yet.
      </div>
    );
  }

  return (
    <div className="flex h-64 flex-col items-center justify-between sm:flex-row">
      <div className="h-52 w-full sm:w-1/2">
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie
              data={data}
              dataKey="count"
              nameKey="status"
              cx="50%"
              cy="50%"
              innerRadius={48}
              outerRadius={76}
              paddingAngle={3}
            >
              {data.map((entry) => (
                <Cell
                  key={entry.status}
                  fill={STATUS_COLORS[entry.status] || "#6366F1"}
                />
              ))}
            </Pie>
            <Tooltip
              contentStyle={{
                borderRadius: "10px",
                border: "1px solid #E2E8F0",
                fontSize: "12px",
              }}
            />
          </PieChart>
        </ResponsiveContainer>
      </div>
      <div className="w-full space-y-2 sm:w-1/2 sm:pl-4">
        {data.map((entry) => (
          <div key={entry.status} className="flex items-center justify-between text-xs">
            <div className="flex items-center gap-2">
              <span
                className="h-2.5 w-2.5 rounded-full"
                style={{ backgroundColor: STATUS_COLORS[entry.status] || "#6366F1" }}
              />
              <span className="text-slate-600">{entry.status}</span>
            </div>
            <span className="font-semibold text-slate-900">{entry.count}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
