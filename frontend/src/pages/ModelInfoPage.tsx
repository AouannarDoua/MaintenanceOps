import { CheckCircle2, CircleSlash, ShieldAlert, Target, TriangleAlert } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router";

import { useModelCard, usePredictionStats } from "@/api/queries";
import type { ModelCard } from "@/api/types";
import { PageHeader } from "@/components/layout/PageHeader";
import { LoadingState, QueryView } from "@/components/states/States";
import { Card, KeyValueList } from "@/components/ui/primitives";
import {
  formatDateTime,
  formatDecimal,
  formatDuration,
  formatInteger,
  MISSING,
} from "@/lib/format";

/** Explicit wording for identifiers that are not recorded for this artifact. */
function orMissing(value: string | null | undefined, reason: string): ReactNode {
  if (value) return value;
  return <span className="font-sans text-muted italic">{reason}</span>;
}

function formatBytes(bytes: number | null): string {
  if (bytes === null) return MISSING;
  return bytes >= 1024 * 1024
    ? `${formatDecimal(bytes / 1024 / 1024, 2)} MiB`
    : `${formatDecimal(bytes / 1024, 1)} KiB`;
}

export function ModelInfoPage() {
  const card = useModelCard();
  return (
    <>
      <PageHeader
        title="Model Information"
        description="Model Card of the model actually loaded by the API, generated from the verified bundle: identity, configuration, training data, traceability and limits."
      />
      <QueryView query={card} loading={<LoadingState label="Loading Model Card" lines={8} />}>
        {(data) => <ModelCardView card={data} />}
      </QueryView>
    </>
  );
}

function ModelCardView({ card }: { card: ModelCard }) {
  const stats = usePredictionStats(365);
  const t = card.traceability;
  const policy = card.promotion_policy;
  return (
    <div className="space-y-6">
      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Identity">
          <KeyValueList
            items={[
              { label: "Model version", value: card.model_version, mono: true },
              {
                label: "Version source",
                value:
                  card.model_version_source === "registry"
                    ? "Model registry"
                    : "Derived from the artifact SHA-256 (not registered)",
                wrap: true,
              },
              { label: "Configuration", value: card.config },
              { label: "Architecture", value: card.architecture },
              { label: "Decision threshold", value: String(card.decision_threshold) },
              {
                label: "Score calibrated",
                value: card.score_is_calibrated ? "Yes" : "No: the risk score is not a probability",
                wrap: true,
              },
              { label: "Loaded by the API", value: formatDateTime(card.loaded_at) },
            ]}
          />
        </Card>
        <Card title="Training data">
          <KeyValueList
            items={[
              { label: "Dataset version", value: card.training.dataset_version },
              { label: "Training rows", value: formatInteger(card.training.train_rows) },
              { label: "Failures in training", value: formatInteger(card.training.train_failures) },
              {
                label: "Training data SHA-256",
                value: orMissing(card.training.train_data_sha256, "Not recorded"),
                mono: true,
                title: card.training.train_data_sha256 ?? undefined,
              },
              { label: "Trained at", value: formatDateTime(card.training.training_date) },
              {
                label: "Training duration",
                value: formatDuration(card.training.training_duration_seconds),
              },
            ]}
          />
        </Card>
      </div>

      <Card
        title="Traceability"
        description="Identifiers linking this artifact to its code, data and experiment. Missing identifiers are shown as such, never guessed."
      >
        <KeyValueList
          items={[
            {
              label: "Artifact SHA-256",
              value: t.artifact_sha256,
              mono: true,
              title: t.artifact_sha256,
            },
            { label: "Artifact size", value: formatBytes(t.artifact_size_bytes) },
            {
              label: "Git commit",
              value: orMissing(
                t.git_commit
                  ? `${t.git_commit}${t.git_dirty ? " (uncommitted changes)" : ""}`
                  : null,
                "Not recorded",
              ),
              mono: true,
              title: t.git_commit ?? undefined,
            },
            {
              label: "DVC data hash",
              value: orMissing(t.dvc_hash, "Not recorded for this artifact"),
              mono: true,
              wrap: true,
            },
            {
              label: "MLflow run",
              value: orMissing(t.mlflow_run_id, "Not recorded for this artifact"),
              mono: true,
              wrap: true,
            },
            {
              label: "Model Registry",
              value: orMissing(
                t.registered_model && t.registry_version
                  ? `${t.registered_model}, version ${t.registry_version}`
                  : null,
                "Not a registered release",
              ),
              mono: true,
              wrap: true,
            },
            {
              label: "Validation set SHA-256",
              value: orMissing(t.validation_set_sha256, "Not recorded"),
              mono: true,
              title: t.validation_set_sha256 ?? undefined,
            },
          ]}
        />
      </Card>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Configuration">
          <h3 className="text-sm font-medium text-muted">Hyperparameters</h3>
          <KeyValueList
            items={Object.entries(card.params).map(([key, value]) => ({
              label: key,
              value: value === null ? "null" : String(value),
              mono: true,
            }))}
          />
          <h3 className="mt-4 text-sm font-medium text-muted">Inputs</h3>
          <p className="mt-1 text-sm text-ink">{card.input_features.join(", ")}</p>
          <h3 className="mt-4 text-sm font-medium text-muted">
            Derived features (inside the pipeline)
          </h3>
          <p className="mt-1 text-sm text-ink">
            {card.feature_engineering?.enabled
              ? card.feature_engineering.derived_features.join(", ")
              : "None"}
          </p>
        </Card>
        <Card
          title="Validation metrics"
          description={`${formatInteger(card.validation_metrics.n_samples)} machines, ${formatInteger(card.validation_metrics.n_failures)} failures, threshold ${card.validation_metrics.threshold}`}
          actions={
            <Link to="/performance" className="text-sm font-medium text-primary hover:underline">
              Full evaluation
            </Link>
          }
        >
          <KeyValueList
            items={[
              { label: "F1 macro", value: formatDecimal(card.validation_metrics.f1_macro) },
              {
                label: "Recall (failure)",
                value: formatDecimal(card.validation_metrics.recall_failure),
              },
              {
                label: "Precision (failure)",
                value: formatDecimal(card.validation_metrics.precision_failure),
              },
              {
                label: "Average precision",
                value: formatDecimal(card.validation_metrics.average_precision),
              },
              { label: "ROC-AUC", value: formatDecimal(card.validation_metrics.roc_auc) },
              {
                label: "Brier score",
                value: formatDecimal(card.validation_metrics.brier_score, 4),
              },
            ]}
          />
        </Card>
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <ListCard title="Intended use" icon={<Target size={16} />} items={card.intended_use} />
        <ListCard title="Out of scope" icon={<CircleSlash size={16} />} items={card.out_of_scope} />
        <ListCard title="Limitations" icon={<TriangleAlert size={16} />} items={card.limitations} />
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card
          title="Promotion policy"
          description="Rules a retrained candidate must pass to replace this model (frozen before any scenario)."
        >
          {policy ? (
            <>
              <KeyValueList
                items={[
                  {
                    label: "Policy version",
                    value: `v${policy.policy_version} (${policy.status})`,
                  },
                  { label: "Frozen on", value: policy.frozen_on ?? MISSING },
                ]}
              />
              <table className="mt-3 w-full text-sm">
                <caption className="sr-only">Promotion thresholds</caption>
                <thead className="text-left text-xs text-muted">
                  <tr className="border-b border-line">
                    <th scope="col" className="px-2 pb-2 font-medium">
                      Metric
                    </th>
                    <th scope="col" className="px-2 pb-2 text-right font-medium">
                      Minimum
                    </th>
                    <th scope="col" className="px-2 pb-2 text-right font-medium">
                      Max drop vs stable
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(policy.absolute_thresholds).map(([key, min]) => (
                    <tr key={key} className="border-b border-line last:border-0">
                      <th scope="row" className="px-2 py-1 text-left font-normal">
                        {key}
                      </th>
                      <td className="tabular px-2 py-1 text-right">{min}</td>
                      <td className="tabular px-2 py-1 text-right">
                        {policy.non_regression_tolerance[key] ?? MISSING}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </>
          ) : (
            <p className="text-sm text-muted">No promotion policy in this bundle.</p>
          )}
        </Card>
        <Card
          title="Versions"
          description="Model versions that served the stored predictions (last 365 days)."
        >
          {stats.isPending ? (
            <LoadingState lines={2} />
          ) : stats.data && stats.data.by_model_version.length > 0 ? (
            <KeyValueList
              items={stats.data.by_model_version.map((v) => ({
                label: v.model_version,
                value: (
                  <span className="inline-flex items-center gap-1">
                    {formatInteger(v.total)} predictions
                    {v.model_version === card.model_version && (
                      <span className="inline-flex items-center gap-1 text-good-text">
                        <CheckCircle2 size={14} aria-hidden="true" /> loaded
                      </span>
                    )}
                  </span>
                ),
              }))}
            />
          ) : (
            <p className="text-sm text-muted">
              {stats.isError ? "History unavailable." : "No prediction stored yet."}
            </p>
          )}
          <h3 className="mt-4 text-sm font-medium text-muted">Runtime of the artifact</h3>
          <KeyValueList
            items={[
              { label: "Python", value: card.runtime?.python_version ?? MISSING },
              ...Object.entries(card.runtime?.library_versions ?? {}).map(([name, version]) => ({
                label: name,
                value: version ?? MISSING,
              })),
            ]}
          />
        </Card>
      </div>
      <p className="flex items-center gap-2 text-xs text-muted">
        <ShieldAlert size={14} aria-hidden="true" />
        Every value on this page comes from the API (GET /model-card and the stored history);
        nothing is typed in by hand.
      </p>
    </div>
  );
}

function ListCard({ title, icon, items }: { title: string; icon: ReactNode; items: string[] }) {
  return (
    <Card title={title}>
      <ul className="space-y-2 text-sm text-ink">
        {items.map((item) => (
          <li key={item} className="flex gap-2">
            <span className="mt-0.5 shrink-0 text-muted" aria-hidden="true">
              {icon}
            </span>
            {item}
          </li>
        ))}
      </ul>
    </Card>
  );
}
