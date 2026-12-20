/**
 * Daily predictions, stacked by predicted label (counts from the stored history).
 * Data-viz rules: categorical slots 1-2, thin bars with a 2px surface gap, rounded top,
 * recessive horizontal grid, legend for the two series, hover tooltip, and a table view.
 */

import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import type { DailyCount } from "@/api/types";
import { formatInteger, formatShortDate } from "@/lib/format";

interface Row {
  date: string;
  normal: number;
  failure_risk: number;
}

function toRows(daily: DailyCount[]): Row[] {
  return daily.map((d) => ({
    date: d.date,
    normal: d.total - d.failure_risk,
    failure_risk: d.failure_risk,
  }));
}

const SERIES = [
  { key: "normal", name: "Normal", color: "var(--series-1)" },
  { key: "failure_risk", name: "Failure risk", color: "var(--series-2)" },
] as const;

export function DailyPredictionsChart({ daily }: { daily: DailyCount[] }) {
  const rows = toRows(daily);
  return (
    <figure>
      <div className="h-64 w-full" aria-hidden="true">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart
            data={rows}
            margin={{ top: 8, right: 8, bottom: 0, left: -16 }}
            barCategoryGap="20%"
          >
            <CartesianGrid vertical={false} stroke="var(--grid)" />
            <XAxis
              dataKey="date"
              tickFormatter={formatShortDate}
              tick={{ fill: "var(--text-muted)", fontSize: 12 }}
              axisLine={{ stroke: "var(--axis)" }}
              tickLine={false}
              minTickGap={16}
            />
            <YAxis
              allowDecimals={false}
              tick={{ fill: "var(--text-muted)", fontSize: 12 }}
              axisLine={false}
              tickLine={false}
              width={48}
            />
            <Tooltip
              cursor={{ fill: "var(--surface-2)" }}
              labelFormatter={(label) => formatShortDate(String(label))}
              contentStyle={{
                background: "var(--surface)",
                border: "1px solid var(--border)",
                borderRadius: 8,
                color: "var(--text)",
                fontSize: 12,
              }}
              itemStyle={{ color: "var(--text)" }}
            />
            <Legend
              iconType="square"
              itemSorter={null}
              wrapperStyle={{ fontSize: 12, color: "var(--text-muted)" }}
              formatter={(value) => <span style={{ color: "var(--text-muted)" }}>{value}</span>}
            />
            {SERIES.map((s, i) => (
              <Bar
                key={s.key}
                dataKey={s.key}
                name={s.name}
                stackId="labels"
                fill={s.color}
                stroke="var(--surface)"
                strokeWidth={2}
                maxBarSize={28}
                radius={i === SERIES.length - 1 ? [4, 4, 0, 0] : 0}
                isAnimationActive={false}
              />
            ))}
          </BarChart>
        </ResponsiveContainer>
      </div>
      <figcaption className="sr-only">Daily predictions by predicted label</figcaption>
      <table className="sr-only">
        <caption>Daily predictions (UTC days)</caption>
        <thead>
          <tr>
            <th scope="col">Date</th>
            <th scope="col">Normal</th>
            <th scope="col">Failure risk</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.date}>
              <th scope="row">{r.date}</th>
              <td>{formatInteger(r.normal)}</td>
              <td>{formatInteger(r.failure_risk)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </figure>
  );
}
