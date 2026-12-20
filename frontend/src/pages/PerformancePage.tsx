import { FlaskConical, Info } from "lucide-react";
import { type ReactNode, useState } from "react";

import { useModelCard, useModelPerformance } from "@/api/queries";
import type { ConfusionMatrix, EvaluationMetrics, PerformanceReport } from "@/api/types";
import { CurveChart } from "@/components/charts/CurveChart";
import { ModelBarChart } from "@/components/charts/ModelBarChart";
import { PageHeader } from "@/components/layout/PageHeader";
import { EmptyState, LoadingState, QueryView } from "@/components/states/States";
import { Card, StatTile } from "@/components/ui/primitives";
import { cx } from "@/lib/cx";
import { formatDecimal, formatInteger, formatPercent, shortHash } from "@/lib/format";
import { displayModelName, loadedComparisonName } from "@/lib/models";

const METRICS = [
  { key: "f1_macro", label: "F1 macro" },
  { key: "recall_failure", label: "Recall (failure)" },
  { key: "precision_failure", label: "Precision (failure)" },
  { key: "average_precision", label: "Average precision" },
  { key: "roc_auc", label: "ROC-AUC" },
] as const;

type MetricKey = (typeof METRICS)[number]["key"];

export function PerformancePage() {
  const performance = useModelPerformance();
  return (
    <>
      <PageHeader
        title="Model Performance"
        description="Evaluation of the loaded model on the validation set, read from the model bundle. The independent test set is not used here."
      />
      <QueryView
        query={performance}
        loading={<LoadingState label="Loading evaluation" lines={8} />}
      >
        {(report) => <PerformanceContent report={report} />}
      </QueryView>
    </>
  );
}

function NotAvailable({ what }: { what: string }) {
  return (
    <EmptyState
      title="Not available"
      message={`${what} is not part of this model bundle's evaluation report.`}
    />
  );
}

function PerformanceContent({ report }: { report: PerformanceReport }) {
  const m = report.metrics;
  const cm = m.confusion_matrix;
  const ci = (key: string) => {
    const interval = report.bootstrap?.[key];
    return interval
      ? `95% CI ${formatDecimal(interval.ci95_low)}–${formatDecimal(interval.ci95_high)}`
      : "No bootstrap interval";
  };
  return (
    <div className="space-y-6">
      <div className="flex gap-3 rounded-xl border border-line bg-surface p-4 text-sm shadow-sm">
        <FlaskConical size={18} className="mt-0.5 shrink-0 text-primary" aria-hidden="true" />
        <div className="space-y-1 text-muted">
          <p className="text-ink">
            Model <span className="font-mono text-xs">{report.model_version}</span> (config{" "}
            {report.config}) evaluated on the <strong>{report.evaluated_on ?? "validation"}</strong>{" "}
            set: {formatInteger(m.n_samples)} machines, {formatInteger(m.n_failures)} failures (
            {formatPercent(m.n_failures / m.n_samples)}), decision threshold {m.threshold}.
          </p>
          <p>
            Test set used:{" "}
            <strong className="text-ink">{report.test_set_used ? "yes" : "no"}</strong> (reserved
            for the final evaluation). Validation set SHA-256{" "}
            <span className="font-mono text-xs" title={report.validation_set_sha256 ?? undefined}>
              {shortHash(report.validation_set_sha256)}
            </span>
            . With only {m.n_failures} failures, differences of one or two errors are within noise.
          </p>
        </div>
      </div>

      <section aria-label="Validation metrics" className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <StatTile label="F1 macro" value={formatDecimal(m.f1_macro)} hint={ci("f1_macro")} />
        <StatTile
          label="Recall (failure)"
          value={formatDecimal(m.recall_failure)}
          hint={ci("recall_failure")}
        />
        <StatTile
          label="Precision (failure)"
          value={formatDecimal(m.precision_failure)}
          hint={ci("precision_failure")}
        />
        <StatTile
          label="Average precision"
          value={formatDecimal(m.average_precision)}
          hint={ci("average_precision")}
        />
        <StatTile
          label="ROC-AUC"
          value={formatDecimal(m.roc_auc)}
          hint={`Balanced accuracy ${formatDecimal(m.balanced_accuracy)}`}
        />
        <StatTile
          label="Brier score"
          value={formatDecimal(m.brier_score, 4)}
          hint={
            report.calibration
              ? `Constant predictor: ${formatDecimal(report.calibration.brier_constant_prior, 4)} (lower is better)`
              : "Lower is better"
          }
        />
      </section>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Confusion matrix" description={`Validation set, threshold ${m.threshold}`}>
          <ConfusionMatrixTable cm={cm} />
        </Card>
        <Card title="What the errors mean">
          <ul className="space-y-3 text-sm text-ink">
            <li>
              <strong>{formatInteger(cm.fn)}</strong> of {formatInteger(cm.fn + cm.tp)} real
              failures were missed (false negatives, {formatPercent(cm.fn / (cm.fn + cm.tp))}).
            </li>
            <li>
              <strong>{formatInteger(cm.fp)}</strong> of {formatInteger(cm.fp + cm.tn)} normal
              machines were flagged (false alarms, {formatPercent(cm.fp / (cm.fp + cm.tn))}).
            </li>
            <li>
              {formatInteger(cm.tp + cm.fp)} machines flagged in total, of which{" "}
              {formatPercent(cm.tp / Math.max(cm.tp + cm.fp, 1))} were real failures (precision).
            </li>
            {report.study?.false_negatives_by_mode &&
              Object.entries(report.study.false_negatives_by_mode)
                .filter(([name]) => name.includes("artifact"))
                .map(([name, modes]) => (
                  <li key={name}>
                    Missed failures by failure mode:{" "}
                    {Object.entries(modes)
                      .map(([mode, count]) => `${mode} ${count}`)
                      .join(", ")}
                    .
                  </li>
                ))}
          </ul>
        </Card>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="ROC curve" description={`Area under the curve ${formatDecimal(m.roc_auc)}`}>
          {report.curves?.roc.length ? (
            <CurveChart
              points={report.curves.roc.map((p) => ({
                x: p.fpr,
                y: p.tpr,
                threshold: p.threshold,
              }))}
              xLabel="False positive rate"
              yLabel="True positive rate"
              reference={{ kind: "diagonal", label: "random ranking" }}
              marker={{
                x: cm.fp / (cm.fp + cm.tn),
                y: m.recall_failure,
                label: `threshold ${m.threshold}`,
              }}
              summary={`ROC curve with ${report.curves.roc.length} points, AUC ${formatDecimal(m.roc_auc)}.`}
            />
          ) : (
            <NotAvailable what="The ROC curve" />
          )}
        </Card>
        <Card
          title="Precision-recall curve"
          description={`Average precision ${formatDecimal(m.average_precision)}`}
        >
          {report.curves?.pr.length ? (
            <CurveChart
              points={report.curves.pr.map((p) => ({
                x: p.recall,
                y: p.precision,
                threshold: p.threshold,
              }))}
              xLabel="Recall"
              yLabel="Precision"
              reference={{
                kind: "horizontal",
                y: m.n_failures / m.n_samples,
                label: `failure rate ${formatPercent(m.n_failures / m.n_samples)} (random ranking)`,
              }}
              marker={{
                x: m.recall_failure,
                y: m.precision_failure,
                label: `threshold ${m.threshold}`,
                labelPosition: "left",
              }}
              summary={`Precision-recall curve with ${report.curves.pr.length} points, average precision ${formatDecimal(m.average_precision)}.`}
            />
          ) : (
            <NotAvailable what="The precision-recall curve" />
          )}
        </Card>
      </div>

      <Card
        title="Decision threshold sweep"
        description="Descriptive only: measured on the validation set, so it was not used to choose the threshold (kept at 0.5, see the Model Card)."
      >
        {report.threshold_sweep?.length ? (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[520px] text-sm">
              <caption className="sr-only">Metrics by decision threshold</caption>
              <thead className="text-left text-xs text-muted">
                <tr className="border-b border-line">
                  <th scope="col" className="px-2 pb-2 font-medium">
                    Threshold
                  </th>
                  <th scope="col" className="px-2 pb-2 text-right font-medium">
                    Missed failures (FN)
                  </th>
                  <th scope="col" className="px-2 pb-2 text-right font-medium">
                    False alarms (FP)
                  </th>
                  <th scope="col" className="px-2 pb-2 text-right font-medium">
                    Recall
                  </th>
                  <th scope="col" className="px-2 pb-2 text-right font-medium">
                    Precision
                  </th>
                  <th scope="col" className="px-2 pb-2 text-right font-medium">
                    F1 macro
                  </th>
                </tr>
              </thead>
              <tbody>
                {report.threshold_sweep.map((row) => {
                  const current = Math.abs(row.threshold - m.threshold) < 1e-9;
                  return (
                    <tr
                      key={row.threshold}
                      className={cx(
                        "border-b border-line last:border-0",
                        current && "bg-primary-soft font-medium",
                      )}
                      aria-current={current ? "true" : undefined}
                    >
                      <th scope="row" className="tabular px-2 py-1.5 text-left font-normal">
                        {formatDecimal(row.threshold, 2)}
                        {current && <span className="ml-2 text-xs text-primary">in use</span>}
                      </th>
                      <td className="tabular px-2 py-1.5 text-right">{row.fn}</td>
                      <td className="tabular px-2 py-1.5 text-right">{row.fp}</td>
                      <td className="tabular px-2 py-1.5 text-right">
                        {formatDecimal(row.recall_failure)}
                      </td>
                      <td className="tabular px-2 py-1.5 text-right">
                        {formatDecimal(row.precision_failure)}
                      </td>
                      <td className="tabular px-2 py-1.5 text-right">
                        {formatDecimal(row.f1_macro)}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        ) : (
          <NotAvailable what="The threshold sweep" />
        )}
      </Card>

      <CalibrationCard report={report} />
      <ComparisonCard report={report} />
      <StudyCard report={report} />
    </div>
  );
}

function ConfusionMatrixTable({ cm }: { cm: ConfusionMatrix }) {
  const cell = (value: number, rowTotal: number, correct: boolean, label: string) => (
    <td
      className={cx(
        "rounded-lg p-3 text-center",
        correct ? "bg-good-soft text-good-text" : "bg-warning-soft text-warning-text",
      )}
    >
      <div className="tabular text-2xl font-semibold">{formatInteger(value)}</div>
      <div className="text-xs">
        {label} · {formatPercent(value / Math.max(rowTotal, 1))} of row
      </div>
    </td>
  );
  return (
    <table className="w-full border-separate border-spacing-2 text-sm">
      <caption className="sr-only">
        Confusion matrix: rows are actual classes, columns predicted classes
      </caption>
      <thead>
        <tr>
          <td />
          <th scope="col" className="text-xs font-medium text-muted">
            Predicted normal
          </th>
          <th scope="col" className="text-xs font-medium text-muted">
            Predicted failure risk
          </th>
        </tr>
      </thead>
      <tbody>
        <tr>
          <th scope="row" className="text-left text-xs font-medium text-muted">
            Actual normal
          </th>
          {cell(cm.tn, cm.tn + cm.fp, true, "true negatives")}
          {cell(cm.fp, cm.tn + cm.fp, false, "false alarms")}
        </tr>
        <tr>
          <th scope="row" className="text-left text-xs font-medium text-muted">
            Actual failure
          </th>
          {cell(cm.fn, cm.fn + cm.tp, false, "missed failures")}
          {cell(cm.tp, cm.fn + cm.tp, true, "detected failures")}
        </tr>
      </tbody>
    </table>
  );
}

function CalibrationCard({ report }: { report: PerformanceReport }) {
  const cal = report.calibration;
  return (
    <Card
      title="Calibration"
      description="Is the risk score a probability? Each point groups validation machines by score (deciles): mean score against the observed failure rate."
    >
      {cal ? (
        <div className="grid gap-6 lg:grid-cols-2">
          <CurveChart
            points={cal.bins.map((b) => ({ x: b.mean_predicted, y: b.observed_rate }))}
            xLabel="Mean risk score"
            yLabel="Observed failure rate"
            reference={{ kind: "diagonal", label: "perfect calibration" }}
            showDots
            summary={`Reliability diagram with ${cal.bins.length} bins. Mean score ${formatDecimal(cal.mean_predicted_score)}, observed failure rate ${formatDecimal(cal.observed_failure_rate)}.`}
          />
          <div className="space-y-4 text-sm">
            <div className="flex gap-2 rounded-lg border border-line bg-surface-2 p-3 text-ink">
              <Info size={16} className="mt-0.5 shrink-0" aria-hidden="true" />
              <p>
                Mean score <strong>{formatDecimal(cal.mean_predicted_score)}</strong> against an
                observed failure rate of <strong>{formatDecimal(cal.observed_failure_rate)}</strong>
                :{" "}
                {cal.mean_predicted_score > cal.observed_failure_rate * 1.5
                  ? "the score over-estimates the risk. It ranks machines well but is not a probability."
                  : cal.mean_predicted_score < cal.observed_failure_rate / 1.5
                    ? "the score under-estimates the risk; it is not a probability."
                    : "on average the score is close to the observed rate."}{" "}
                Brier score {formatDecimal(report.metrics.brier_score, 4)} against{" "}
                {formatDecimal(cal.brier_constant_prior, 4)} for a constant predictor.
              </p>
            </div>
            {report.score_bands?.length ? (
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <caption className="mb-2 text-left text-xs text-muted">
                    Observed failure rate by score band (validation). This table is what the
                    Prediction page uses as context.
                  </caption>
                  <thead className="text-left text-xs text-muted">
                    <tr className="border-b border-line">
                      <th scope="col" className="px-2 pb-2 font-medium">
                        Score band
                      </th>
                      <th scope="col" className="px-2 pb-2 text-right font-medium">
                        Machines
                      </th>
                      <th scope="col" className="px-2 pb-2 text-right font-medium">
                        Failures
                      </th>
                      <th scope="col" className="px-2 pb-2 text-right font-medium">
                        Observed rate
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {report.score_bands.map((b) => (
                      <tr key={b.low} className="border-b border-line last:border-0">
                        <th scope="row" className="tabular px-2 py-1 text-left font-normal">
                          {formatDecimal(b.low)}–{formatDecimal(b.high)}
                        </th>
                        <td className="tabular px-2 py-1 text-right">{b.n}</td>
                        <td className="tabular px-2 py-1 text-right">{b.failures}</td>
                        <td className="tabular px-2 py-1 text-right">
                          {formatPercent(b.observed_failure_rate)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : null}
          </div>
        </div>
      ) : (
        <NotAvailable what="Calibration" />
      )}
    </Card>
  );
}

function ComparisonCard({ report }: { report: PerformanceReport }) {
  const [metric, setMetric] = useState<MetricKey>("f1_macro");
  const card = useModelCard();
  const loaded = card.data ? loadedComparisonName(card.data) : null;
  const comparison = report.comparison;
  if (!comparison) {
    return (
      <Card title="Model comparison">
        <NotAvailable what="The model comparison" />
      </Card>
    );
  }
  const label = METRICS.find((x) => x.key === metric)!.label;
  const rows = comparison.results.map((r) => ({
    name: `${displayModelName(r.name)}${r.name === loaded ? " (loaded)" : ""}`,
    value: r.validation[metric],
  }));
  return (
    <Card
      title="Model comparison"
      description={`Model selection (phase 3): trained on ${comparison.dataset_version} (${formatInteger(comparison.train_rows)} rows), ${comparison.cv_folds}-fold cross-validation on ${comparison.dataset_version}, then scored on the validation set (${formatInteger(comparison.validation_rows)} rows), threshold ${comparison.threshold}.`}
    >
      <div
        role="radiogroup"
        aria-label="Metric shown in the chart"
        className="mb-4 flex flex-wrap gap-1"
      >
        {METRICS.map((x) => (
          <button
            key={x.key}
            type="button"
            role="radio"
            aria-checked={metric === x.key}
            onClick={() => setMetric(x.key)}
            className={cx(
              "rounded-md px-2.5 py-1 text-sm",
              metric === x.key
                ? "bg-primary-soft font-medium text-primary"
                : "text-muted hover:bg-surface-2",
            )}
          >
            {x.label}
          </button>
        ))}
      </div>
      <ModelBarChart rows={rows} metricLabel={label} />
      <div className="mt-6 overflow-x-auto">
        <table className="w-full min-w-[880px] text-sm">
          <caption className="sr-only">
            Model comparison: validation metrics and cross-validation on{" "}
            {comparison.dataset_version}
          </caption>
          <thead className="text-left text-xs text-muted">
            <tr className="border-b border-line">
              <th scope="col" className="px-2 pb-2 font-medium">
                Model
              </th>
              <th scope="col" className="px-2 pb-2 text-right font-medium">
                F1 macro
              </th>
              <th scope="col" className="px-2 pb-2 text-right font-medium">
                Recall
              </th>
              <th scope="col" className="px-2 pb-2 text-right font-medium">
                Precision
              </th>
              <th scope="col" className="px-2 pb-2 text-right font-medium">
                AP
              </th>
              <th scope="col" className="px-2 pb-2 text-right font-medium">
                ROC-AUC
              </th>
              <th scope="col" className="px-2 pb-2 text-right font-medium">
                FN / FP
              </th>
              <th scope="col" className="px-2 pb-2 text-right font-medium">
                F1 macro CV
              </th>
              <th scope="col" className="px-2 pb-2 text-right font-medium">
                Recall CV
              </th>
            </tr>
          </thead>
          <tbody>
            {comparison.results.map((r) => {
              const v = r.validation;
              const cv = (key: string) => {
                const x = r.cv_d1?.[key];
                return x ? `${formatDecimal(x.mean)} ± ${formatDecimal(x.std)}` : "—";
              };
              const isLoaded = r.name === loaded;
              return (
                <tr
                  key={r.name}
                  className={cx(
                    "border-b border-line last:border-0",
                    isLoaded && "bg-primary-soft",
                  )}
                >
                  <th scope="row" className="px-2 py-1.5 text-left font-medium text-ink">
                    {displayModelName(r.name)}
                    {isLoaded && (
                      <span className="ml-2 text-xs font-normal text-primary">loaded</span>
                    )}
                  </th>
                  <td className="tabular px-2 py-1.5 text-right">{formatDecimal(v.f1_macro)}</td>
                  <td className="tabular px-2 py-1.5 text-right">
                    {formatDecimal(v.recall_failure)}
                  </td>
                  <td className="tabular px-2 py-1.5 text-right">
                    {formatDecimal(v.precision_failure)}
                  </td>
                  <td className="tabular px-2 py-1.5 text-right">
                    {formatDecimal(v.average_precision)}
                  </td>
                  <td className="tabular px-2 py-1.5 text-right">{formatDecimal(v.roc_auc)}</td>
                  <td className="tabular px-2 py-1.5 text-right">
                    {v.confusion_matrix.fn} / {v.confusion_matrix.fp}
                  </td>
                  <td className="tabular px-2 py-1.5 text-right">{cv("f1_macro")}</td>
                  <td className="tabular px-2 py-1.5 text-right">{cv("recall_failure")}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="mt-3 text-xs text-muted">
        Random Forest with physics features was kept for its recall (fewest missed failures);
        XGBoost is better on precision and F1 and is documented as the alternative.
      </p>
    </Card>
  );
}

function StudyCard({ report }: { report: PerformanceReport }) {
  const study = report.study;
  if (!study) {
    return (
      <Card title="Evaluation study">
        <NotAvailable what="The evaluation study" />
      </Card>
    );
  }
  const rows = Object.entries(study.models);
  return (
    <Card
      title="Evaluation study: baselines and calibration"
      description={`Phase 4 study on the validation set at threshold ${study.decision_threshold}: dummy baselines, the loaded artifact, XGBoost and a sigmoid-calibrated variant (not adopted).`}
    >
      <div className="overflow-x-auto">
        <table className="w-full min-w-[760px] text-sm">
          <caption className="sr-only">Evaluation study models</caption>
          <thead className="text-left text-xs text-muted">
            <tr className="border-b border-line">
              <th scope="col" className="px-2 pb-2 font-medium">
                Model
              </th>
              <th scope="col" className="px-2 pb-2 text-right font-medium">
                F1 macro
              </th>
              <th scope="col" className="px-2 pb-2 text-right font-medium">
                Recall
              </th>
              <th scope="col" className="px-2 pb-2 text-right font-medium">
                Precision
              </th>
              <th scope="col" className="px-2 pb-2 text-right font-medium">
                AP
              </th>
              <th scope="col" className="px-2 pb-2 text-right font-medium">
                Brier
              </th>
              <th scope="col" className="px-2 pb-2 text-right font-medium">
                FN / FP
              </th>
            </tr>
          </thead>
          <tbody>
            {rows.map(([name, v]) => (
              <StudyRow key={name} name={name} v={v} />
            ))}
          </tbody>
        </table>
      </div>
      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        {study.paired_bootstrap_rf_minus_xgb && (
          <div>
            <h3 className="text-sm font-semibold text-ink">
              Random Forest minus XGBoost (paired bootstrap)
            </h3>
            <table className="mt-2 w-full text-sm">
              <caption className="sr-only">Paired bootstrap differences</caption>
              <thead className="text-left text-xs text-muted">
                <tr className="border-b border-line">
                  <th scope="col" className="px-2 pb-2 font-medium">
                    Metric
                  </th>
                  <th scope="col" className="px-2 pb-2 text-right font-medium">
                    Mean difference
                  </th>
                  <th scope="col" className="px-2 pb-2 text-right font-medium">
                    95% CI
                  </th>
                  <th scope="col" className="px-2 pb-2 text-right font-medium">
                    RF better
                  </th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(study.paired_bootstrap_rf_minus_xgb).map(([key, d]) => (
                  <tr key={key} className="border-b border-line last:border-0">
                    <th scope="row" className="px-2 py-1 text-left font-normal">
                      {METRICS.find((x) => x.key === key)?.label ?? key}
                    </th>
                    <td className="tabular px-2 py-1 text-right">{formatSigned(d.mean_diff)}</td>
                    <td className="tabular px-2 py-1 text-right">
                      {formatSigned(d.ci95_low)} to {formatSigned(d.ci95_high)}
                    </td>
                    <td className="tabular px-2 py-1 text-right">
                      {formatPercent(d.share_a_better, 0)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="mt-2 text-xs text-muted">
              An interval containing 0 means no clear difference.
            </p>
          </div>
        )}
        {study.oof_threshold_on_d1 && (
          <div>
            <h3 className="text-sm font-semibold text-ink">
              Best threshold found without the validation set
            </h3>
            <ul className="mt-2 space-y-1 text-sm text-ink">
              {Object.entries(study.oof_threshold_on_d1).map(([name, t]) => (
                <li key={name}>
                  {displayModelName(name)}: {formatDecimal(t.threshold, 2)} (out-of-fold F1 macro{" "}
                  {formatDecimal(t.oof_f1_macro_at_best)} against{" "}
                  {formatDecimal(t.oof_f1_macro_at_0_5)} at 0.5)
                </li>
              ))}
            </ul>
            <p className="mt-2 text-xs text-muted">
              Out-of-fold predictions on the training data only. The threshold was kept at 0.5: a
              missed failure costs more than a false alarm.
            </p>
          </div>
        )}
      </div>
    </Card>
  );
}

function StudyRow({ name, v }: { name: string; v: EvaluationMetrics }): ReactNode {
  return (
    <tr
      className={cx(
        "border-b border-line last:border-0",
        name.includes("artifact") && "bg-primary-soft",
      )}
    >
      <th scope="row" className="px-2 py-1.5 text-left font-medium text-ink">
        {displayModelName(name)}
      </th>
      <td className="tabular px-2 py-1.5 text-right">{formatDecimal(v.f1_macro)}</td>
      <td className="tabular px-2 py-1.5 text-right">{formatDecimal(v.recall_failure)}</td>
      <td className="tabular px-2 py-1.5 text-right">{formatDecimal(v.precision_failure)}</td>
      <td className="tabular px-2 py-1.5 text-right">{formatDecimal(v.average_precision)}</td>
      <td className="tabular px-2 py-1.5 text-right">{formatDecimal(v.brier_score, 4)}</td>
      <td className="tabular px-2 py-1.5 text-right">
        {v.confusion_matrix.fn} / {v.confusion_matrix.fp}
      </td>
    </tr>
  );
}

function formatSigned(value: number): string {
  return `${value > 0 ? "+" : ""}${formatDecimal(value)}`;
}
