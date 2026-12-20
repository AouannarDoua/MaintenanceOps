/**
 * Single-series XY curve on [0, 1] x [0, 1] (ROC, precision-recall, reliability diagram).
 * One series -> no legend; a dashed reference (chance / prevalence / perfect calibration)
 * and an optional marked operating point. Values come from the evaluation report as-is.
 */

import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceDot,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { formatDecimal } from "@/lib/format";

export interface CurvePoint {
  x: number;
  y: number;
  threshold?: number;
}

const tick = { fill: "var(--text-muted)", fontSize: 12 };

export function CurveChart({
  points,
  xLabel,
  yLabel,
  reference,
  marker,
  showDots = false,
  summary,
}: {
  points: CurvePoint[];
  xLabel: string;
  yLabel: string;
  /** "diagonal" (y = x) or a horizontal baseline at the given y. */
  reference?:
    { kind: "diagonal"; label: string } | { kind: "horizontal"; y: number; label: string };
  marker?: { x: number; y: number; label: string; labelPosition?: "left" | "right" };
  showDots?: boolean;
  /** Text alternative read by screen readers (the chart itself is hidden from them). */
  summary: string;
}) {
  return (
    <figure>
      <div className="h-64 w-full" aria-hidden="true">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={points} margin={{ top: 8, right: 16, bottom: 20, left: 0 }}>
            <CartesianGrid stroke="var(--grid)" />
            <XAxis
              type="number"
              dataKey="x"
              domain={[0, 1]}
              ticks={[0, 0.25, 0.5, 0.75, 1]}
              tick={tick}
              axisLine={{ stroke: "var(--axis)" }}
              tickLine={false}
              label={{
                value: xLabel,
                position: "insideBottom",
                offset: -12,
                fill: "var(--text-muted)",
                fontSize: 12,
              }}
            />
            <YAxis
              type="number"
              domain={[0, 1]}
              ticks={[0, 0.25, 0.5, 0.75, 1]}
              tick={tick}
              axisLine={false}
              tickLine={false}
              width={44}
              label={{
                value: yLabel,
                angle: -90,
                position: "insideLeft",
                offset: 10,
                fill: "var(--text-muted)",
                fontSize: 12,
                style: { textAnchor: "middle" },
              }}
            />
            {reference?.kind === "diagonal" && (
              <ReferenceLine
                segment={[
                  { x: 0, y: 0 },
                  { x: 1, y: 1 },
                ]}
                stroke="var(--axis)"
                strokeDasharray="4 4"
                ifOverflow="extendDomain"
              />
            )}
            {reference?.kind === "horizontal" && (
              <ReferenceLine y={reference.y} stroke="var(--axis)" strokeDasharray="4 4" />
            )}
            <Tooltip
              cursor={{ stroke: "var(--axis)" }}
              contentStyle={{
                background: "var(--surface)",
                border: "1px solid var(--border)",
                borderRadius: 8,
                color: "var(--text)",
                fontSize: 12,
              }}
              labelFormatter={(value) => `${xLabel}: ${formatDecimal(Number(value))}`}
              formatter={(value, _name, item) => {
                const threshold = (item.payload as CurvePoint).threshold;
                return [
                  `${formatDecimal(Number(value))}${threshold === undefined ? "" : ` (score threshold ${formatDecimal(threshold)})`}`,
                  yLabel,
                ];
              }}
            />
            <Line
              type="linear"
              dataKey="y"
              stroke="var(--series-1)"
              strokeWidth={2}
              dot={
                showDots
                  ? { r: 4, fill: "var(--series-1)", stroke: "var(--surface)", strokeWidth: 2 }
                  : false
              }
              activeDot={{ r: 5, stroke: "var(--surface)", strokeWidth: 2 }}
              isAnimationActive={false}
            />
            {marker && (
              <ReferenceDot
                x={marker.x}
                y={marker.y}
                r={6}
                fill="var(--series-2)"
                stroke="var(--surface)"
                strokeWidth={2}
                label={{
                  value: marker.label,
                  position: "right",
                  fill: "var(--text)",
                  fontSize: 12,
                }}
              />
            )}
          </LineChart>
        </ResponsiveContainer>
      </div>
      <figcaption className="mt-1 text-xs text-muted">
        {reference && <span>Dashed line: {reference.label}. </span>}
        {marker && <span>Orange point: {marker.label}.</span>}
      </figcaption>
      <p className="sr-only">{summary}</p>
    </figure>
  );
}
