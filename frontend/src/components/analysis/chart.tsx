"use client";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
export type ChartPoint = { label: string; seconds: number };
export function TimeChart({ data }: { data: ChartPoint[] }) {
  return (
    <div
      className="analysis-chart"
      aria-hidden="true"
      style={{ height: Math.max(180, data.length * 48 + 60) }}
    >
      <ResponsiveContainer width="100%" height="100%" minWidth={0}>
        <BarChart
          data={data}
          layout="vertical"
          margin={{ left: 8, top: 8, right: 20, bottom: 12 }}
          accessibilityLayer={false}
        >
          <CartesianGrid stroke="var(--border)" horizontal={false} />
          <XAxis
            type="number"
            domain={[0, "auto"]}
            tick={{ fill: "var(--muted)", fontSize: 14 }}
            stroke="var(--control)"
          />
          <YAxis
            type="category"
            dataKey="label"
            width="auto"
            tickFormatter={(label: string) =>
              label.length > 32 ? label.slice(0, 29) + "…" : label
            }
            tick={{ fill: "var(--text)", fontSize: 14 }}
            stroke="var(--control)"
          />
          <Tooltip
            cursor={{ fill: "var(--accent)" }}
            contentStyle={{
              background: "var(--surface)",
              border: "1px solid var(--border)",
              color: "var(--text)",
            }}
            labelStyle={{ color: "var(--text)" }}
            itemStyle={{ color: "var(--text)" }}
          />
          <Bar
            dataKey="seconds"
            name="Seconds"
            fill="var(--primary)"
            isAnimationActive={false}
            maxBarSize={28}
          />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
