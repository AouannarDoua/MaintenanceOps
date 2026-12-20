/** Dashboard: real history statistics, the loaded model and the service state. */

import { AlertTriangle, Gauge, ListChecks, Timer } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";

import {
  useModelCard,
  usePredictionStats,
  useRecentPredictions,
  useSystemInfo,
} from "@/api/queries";
import type { PredictionStats, ProductType } from "@/api/types";
import { DailyPredictionsChart } from "@/components/charts/DailyPredictionsChart";
import { PageHeader } from "@/components/layout/PageHeader";
import { LabelBadge, RiskScore } from "@/components/RiskScore";
import { EmptyState, QueryView } from "@/components/states/States";
import { Card, KeyValueList, Skeleton, StatTile } from "@/components/ui/primitives";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { cx } from "@/lib/cx";
import {
  formatDateTime,
  formatDecimal,
  formatInteger,
  formatMs,
  formatPercent,
  formatRelative,
} from "@/lib/format";

const RANGES = [7, 30, 90] as const;
const PRODUCT_LABELS: Record<ProductType, string> = {
  L: "Low (L)",
  M: "Medium (M)",
  H: "High (H)",
};

function RangeSelector({ value, onChange }: { value: number; onChange: (days: number) => void }) {
  return (
    <div
      role="radiogroup"
      aria-label="Time range"
      className="flex rounded-lg border border-line bg-surface p-0.5"
    >
      {RANGES.map((days) => (
        <button
          key={days}
          type="button"
          role="radio"
          aria-checked={value === days}
          onClick={() => onChange(days)}
          className={cx(
            "rounded-md px-3 py-1 text-sm transition-colors focus-visible:outline-2 focus-visible:outline-primary",
            value === days
              ? "bg-primary-soft font-medium text-primary"
              : "text-muted hover:text-ink",
          )}
        >
          {days} days
        </button>
      ))}
    </div>
  );
}

function KpiRow({ stats }: { stats: PredictionStats }) {
  return (
    <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
      <StatTile
        label="Predictions"
        icon={<ListChecks size={16} />}
        value={formatInteger(stats.total)}
        hint={
          stats.first_at ? `Since ${formatDateTime(stats.first_at)}` : "No prediction stored yet"
        }
      />
      <StatTile
        label="Flagged as failure risk"
        icon={<AlertTriangle size={16} />}
        value={formatInteger(stats.failure_risk)}
        hint={
          stats.failure_risk_share === null
            ? "Share not available"
            : `${formatPercent(stats.failure_risk_share)} of all predictions`
        }
      />
      <StatTile
        label="Mean risk score"
        icon={<Gauge size={16} />}
        value={formatDecimal(stats.mean_risk_score)}
        hint="Model score, not a calibrated probability"
      />
      <StatTile
        label="Server latency (p95)"
        icon={<Timer size={16} />}
        value={formatMs(stats.latency?.p95_ms)}
        hint={
          stats.latency
            ? `p50 ${formatMs(stats.latency.p50_ms)} · last ${formatInteger(stats.latency.window)} predictions`
            : "No prediction measured yet"
        }
      />
    </div>
  );
}

function KpiSkeleton() {
  return (
    <div
      className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4"
      role="status"
      aria-label="Loading statistics"
    >
      {Array.from({ length: 4 }, (_, i) => (
        <Skeleton key={i} className="h-[106px] rounded-xl" />
      ))}
    </div>
  );
}

function ActivityCard({ stats }: { stats: PredictionStats }) {
  const inRange = stats.daily.reduce((sum, d) => sum + d.total, 0);
  return (
    <Card
      title="Daily predictions"
      description={`Last ${stats.days} days (UTC), by predicted label · ${formatInteger(inRange)} in range`}
    >
      {inRange === 0 ? (
        <EmptyState
          title="No predictions in this period"
          message={
            stats.total === 0
              ? "Predictions appear here as soon as they are made from the Prediction page or POST /predict."
              : "Choose a longer time range to see older predictions."
          }
        />
      ) : (
        <DailyPredictionsChart daily={stats.daily} />
      )}
    </Card>
  );
}

function ProductBreakdown({ stats }: { stats: PredictionStats }) {
  const types: ProductType[] = ["L", "M", "H"];
  return (
    <Card title="By product variant" description="All stored predictions">
      {stats.total === 0 ? (
        <p className="text-sm text-muted">No data yet.</p>
      ) : (
        <>
          <table className="w-full text-sm">
            <thead className="text-left text-xs text-muted">
              <tr>
                <th className="pb-2 font-medium">Variant</th>
                <th className="pb-2 text-right font-medium">Predictions</th>
                <th className="pb-2 text-right font-medium">Failure risk</th>
              </tr>
            </thead>
            <tbody className="tabular divide-y divide-line">
              {types.map((t) => {
                const row = stats.by_product_type[t];
                return (
                  <tr key={t}>
                    <td className="py-2 text-ink">{PRODUCT_LABELS[t]}</td>
                    <td className="py-2 text-right text-ink">{formatInteger(row?.total ?? 0)}</td>
                    <td className="py-2 text-right text-ink">
                      {formatInteger(row?.failure_risk ?? 0)}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          <p className="mt-3 text-xs text-muted">
            {formatInteger(stats.out_of_range)} prediction(s) had inputs outside the training range
            (extrapolation).
          </p>
        </>
      )}
    </Card>
  );
}

function ModelSummary() {
  const query = useModelCard();
  return (
    <Card title="Loaded model" description="Metrics measured on the validation set">
      <QueryView query={query}>
        {(card) => {
          const m = card.validation_metrics;
          return (
            <>
              <KeyValueList
                items={[
                  { label: "Version", value: card.model_version, mono: true },
                  { label: "Model", value: `${card.architecture} · ${card.config}` },
                  { label: "Training data", value: card.training.dataset_version },
                  { label: "Decision threshold", value: formatDecimal(card.decision_threshold, 2) },
                ]}
              />
              <div className="mt-4 grid grid-cols-3 gap-2 text-center">
                {[
                  ["F1 macro", m.f1_macro],
                  ["Recall", m.recall_failure],
                  ["Avg. precision", m.average_precision],
                ].map(([label, value]) => (
                  <div key={label as string} className="rounded-lg bg-surface-2 px-2 py-2">
                    <p className="tabular text-lg font-semibold text-ink">
                      {formatDecimal(value as number)}
                    </p>
                    <p className="text-xs text-muted">{label}</p>
                  </div>
                ))}
              </div>
              <p className="mt-3 text-xs text-muted">
                Validation: {formatInteger(m.n_samples)} machines, {formatInteger(m.n_failures)}{" "}
                failures.
              </p>
            </>
          );
        }}
      </QueryView>
    </Card>
  );
}

function ServiceSummary() {
  const query = useSystemInfo();
  return (
    <Card
      title="Service"
      actions={
        <Link to="/system" className="text-sm font-medium text-primary hover:underline">
          Details
        </Link>
      }
    >
      <QueryView query={query}>
        {(info) => (
          <ul className="space-y-2 text-sm">
            <li className="flex items-center justify-between gap-2">
              <span className="text-muted">API</span>
              <StatusBadge status="good" label={`Up · v${info.app.version}`} />
            </li>
            <li className="flex items-center justify-between gap-2">
              <span className="text-muted">Model</span>
              {info.model.ready ? (
                <StatusBadge status="good" label="Loaded" />
              ) : (
                <StatusBadge status="critical" label="Not loaded" />
              )}
            </li>
            <li className="flex items-center justify-between gap-2">
              <span className="text-muted">History database</span>
              {info.database.reachable ? (
                <StatusBadge status="good" label={`Reachable · ${info.database.backend}`} />
              ) : (
                <StatusBadge status="critical" label="Unreachable" />
              )}
            </li>
            <li className="flex items-center justify-between gap-2 pt-1 text-xs text-muted">
              <span>Checked</span>
              <span>{formatRelative(info.checked_at)}</span>
            </li>
          </ul>
        )}
      </QueryView>
    </Card>
  );
}

function RecentPredictions() {
  const query = useRecentPredictions(5);
  return (
    <Card title="Latest predictions" description="Most recent stored predictions">
      <QueryView query={query}>
        {(page) =>
          page.items.length === 0 ? (
            <p className="text-sm text-muted">No prediction stored yet.</p>
          ) : (
            <div className="-mx-2 overflow-x-auto">
              <table className="w-full min-w-[560px] text-sm">
                <thead className="text-left text-xs text-muted">
                  <tr>
                    <th className="px-2 pb-2 font-medium">Time</th>
                    <th className="px-2 pb-2 font-medium">Variant</th>
                    <th className="px-2 pb-2 font-medium">Risk score</th>
                    <th className="px-2 pb-2 font-medium">Decision</th>
                    <th className="px-2 pb-2 font-medium">Model</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line">
                  {page.items.map((p) => (
                    <tr key={p.id}>
                      <td
                        className="whitespace-nowrap px-2 py-2 text-ink"
                        title={formatDateTime(p.created_at)}
                      >
                        {formatRelative(p.created_at)}
                      </td>
                      <td className="px-2 py-2 text-ink">{p.product_type}</td>
                      <td className="px-2 py-2">
                        <RiskScore score={p.risk_score} threshold={p.decision_threshold} />
                      </td>
                      <td className="px-2 py-2">
                        <LabelBadge label={p.label} />
                      </td>
                      <td className="px-2 py-2 font-mono text-xs text-muted">{p.model_version}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )
        }
      </QueryView>
    </Card>
  );
}

export function DashboardPage() {
  const [days, setDays] = useState<number>(30);
  const stats = usePredictionStats(days);

  return (
    <>
      <PageHeader
        title="Dashboard"
        description="Live overview of stored predictions, the model being served and the service state."
        actions={<RangeSelector value={days} onChange={setDays} />}
      />
      <div className="space-y-6">
        <QueryView query={stats} loading={<KpiSkeleton />}>
          {(data) => (
            <>
              <KpiRow stats={data} />
              <div className="grid gap-6 xl:grid-cols-3">
                <div className="space-y-6 xl:col-span-2">
                  <ActivityCard stats={data} />
                  <RecentPredictions />
                </div>
                <div className="space-y-6">
                  <ModelSummary />
                  <ServiceSummary />
                  <ProductBreakdown stats={data} />
                </div>
              </div>
            </>
          )}
        </QueryView>
      </div>
    </>
  );
}
