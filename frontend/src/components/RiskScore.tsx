/** Risk score cell: value + bar with the decision threshold marked. Never called a probability. */

import type { Label } from "@/api/types";
import { formatDecimal } from "@/lib/format";

import { StatusBadge } from "./ui/StatusBadge";

export function RiskScore({ score, threshold }: { score: number; threshold: number }) {
  const percent = Math.min(Math.max(score, 0), 1) * 100;
  return (
    <div
      className="flex items-center gap-2"
      title={`Risk score ${formatDecimal(score)} (threshold ${threshold})`}
    >
      <span className="tabular w-12 text-right text-sm text-ink">{formatDecimal(score)}</span>
      <span className="relative h-1.5 w-20 rounded-full bg-surface-2" aria-hidden="true">
        <span
          className={`absolute inset-y-0 left-0 rounded-full ${score >= threshold ? "bg-[var(--series-2)]" : "bg-[var(--series-1)]"}`}
          style={{ width: `${percent}%` }}
        />
        <span
          className="absolute -inset-y-0.5 w-px bg-ink/60"
          style={{ left: `${threshold * 100}%` }}
        />
      </span>
    </div>
  );
}

export function LabelBadge({ label }: { label: Label }) {
  return label === "failure_risk" ? (
    <StatusBadge status="warning" label="Failure risk" />
  ) : (
    <StatusBadge status="good" label="Normal" />
  );
}

/** Large score gauge for a single prediction: score position against the decision threshold. */
export function RiskGauge({ score, threshold }: { score: number; threshold: number }) {
  const clamp = (v: number) => Math.min(Math.max(v, 0), 1) * 100;
  const flagged = score >= threshold;
  return (
    <div>
      <div className="flex items-baseline gap-2">
        <span className="tabular text-4xl font-semibold tracking-tight text-ink">
          {formatDecimal(score)}
        </span>
        <span className="text-sm text-muted">risk score (0 to 1)</span>
      </div>
      <div
        role="img"
        aria-label={`Risk score ${formatDecimal(score)}, ${flagged ? "at or above" : "below"} the decision threshold ${threshold}`}
        className="relative mt-4 h-3 rounded-full bg-surface-2"
      >
        <div
          className={`absolute inset-y-0 left-0 rounded-full ${flagged ? "bg-[var(--series-2)]" : "bg-[var(--series-1)]"}`}
          style={{ width: `${clamp(score)}%` }}
        />
        <div
          className="absolute -inset-y-1.5 w-0.5 rounded bg-ink"
          style={{ left: `calc(${clamp(threshold)}% - 1px)` }}
        />
      </div>
      <div className="relative mt-1.5 h-4 text-xs text-muted" aria-hidden="true">
        <span className="absolute left-0">0</span>
        <span
          className="absolute -translate-x-1/2 whitespace-nowrap text-ink"
          style={{ left: `${clamp(threshold)}%` }}
        >
          threshold {threshold}
        </span>
        <span className="absolute right-0">1</span>
      </div>
    </div>
  );
}
