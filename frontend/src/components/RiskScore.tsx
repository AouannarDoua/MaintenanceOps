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
