/**
 * Response types of the MaintenanceOps API (source of truth: FastAPI /openapi.json and
 * docs/DEVOPS_HANDOFF.md §3-4). Only fields used by the UI are typed strictly.
 */

export type ProductType = "L" | "M" | "H";
export type Label = "normal" | "failure_risk";

export interface ErrorDetail {
  field: string;
  issue: string;
  received?: unknown;
}

export interface ErrorEnvelope {
  error: string;
  message: string;
  details?: ErrorDetail[] | null;
  request_id?: string | null;
}

export interface HealthResponse {
  status: "ok";
}

export type ReadyResponse =
  { status: "ready"; model_version: string } | { status: "not_ready"; reason: string | null };

export interface PredictionRecord {
  id: number;
  created_at: string;
  product_type: ProductType;
  air_temperature: number;
  process_temperature: number;
  rotational_speed: number;
  torque: number;
  tool_wear: number;
  risk_score: number;
  prediction: 0 | 1;
  label: Label;
  decision_threshold: number;
  model_version: string;
  artifact_sha256: string;
  latency_ms: number;
  out_of_range: boolean;
}

export interface PredictionPage {
  items: PredictionRecord[];
  total: number;
  limit: number;
  offset: number;
}

export interface DailyCount {
  date: string;
  total: number;
  failure_risk: number;
}

export interface PredictionStats {
  total: number;
  failure_risk: number;
  failure_risk_share: number | null;
  mean_risk_score: number | null;
  out_of_range: number;
  first_at: string | null;
  last_at: string | null;
  by_product_type: Partial<Record<ProductType, { total: number; failure_risk: number }>>;
  by_model_version: { model_version: string; total: number }[];
  days: number;
  daily: DailyCount[];
  latency: { window: number; p50_ms: number; p95_ms: number } | null;
}

export interface ValidationMetrics {
  dataset: string | null;
  threshold: number;
  n_samples: number;
  n_failures: number;
  f1_macro: number;
  recall_failure: number;
  precision_failure: number;
  average_precision: number;
  roc_auc: number;
  brier_score: number;
  balanced_accuracy?: number;
  accuracy?: number;
}

export interface ModelCard {
  model_version: string;
  model_version_source: "artifact_sha256" | "registry";
  loaded_at: string;
  architecture: string;
  config: string;
  params: Record<string, unknown>;
  feature_engineering: { enabled: boolean; derived_features: string[] } | null;
  input_features: string[];
  decision_threshold: number;
  score_is_calibrated: boolean;
  training: {
    dataset_version: string;
    train_rows: number | null;
    train_failures: number | null;
    train_data_sha256: string | null;
    training_date: string | null;
    training_duration_seconds: number | null;
  };
  traceability: {
    artifact_sha256: string;
    artifact_size_bytes: number | null;
    git_commit: string | null;
    git_dirty: boolean | null;
    dvc_hash: string | null;
    mlflow_run_id: string | null;
    validation_set_sha256: string | null;
  };
  validation_metrics: ValidationMetrics;
  limitations: string[];
  intended_use: string[];
  out_of_scope: string[];
}

export interface SystemInfo {
  checked_at: string;
  app: {
    name: string;
    version: string;
    environment: string;
    git_sha: string | null;
    started_at: string;
    uptime_seconds: number;
  };
  model: {
    ready: boolean;
    load_error: string | null;
    load_duration_seconds: number | null;
    loaded_at: string | null;
    model_version: string | null;
    artifact_sha256: string | null;
    bundle_dir: string;
  };
  database: {
    backend: string;
    reachable: boolean;
    init_error: string | null;
    predictions_stored: number | null;
  };
  runtime: {
    python: string;
    implementation: string;
    os: string;
    machine: string;
    cpu_count: number | null;
    pid: number;
    process_rss_mb: number | null;
    thread_env: Record<string, string | null>;
    libraries: Record<string, string | null>;
  };
}

export interface PredictionInput {
  product_type: ProductType;
  air_temperature: number;
  process_temperature: number;
  rotational_speed: number;
  torque: number;
  tool_wear: number;
}

export type NumericField = Exclude<keyof PredictionInput, "product_type">;

export interface OutOfRange {
  field: NumericField;
  value: number;
  observed_min: number;
  observed_max: number;
}

export interface ScoreBand {
  low: number;
  high: number;
  n: number;
  failures: number;
  observed_failure_rate: number | null;
}

export interface PredictionResult {
  id: number | null;
  created_at: string;
  prediction: 0 | 1;
  label: Label;
  risk_score: number;
  decision_threshold: number;
  calibrated: false;
  model_version: string;
  artifact_sha256: string;
  out_of_range: OutOfRange[];
  score_band: ScoreBand | null;
  stored: boolean;
}

export interface NumericFieldSchema {
  name: NumericField;
  label: string;
  unit: string;
  step: number;
  min: number;
  max: number;
  observed: { min: number; p01: number; median: number; p99: number; max: number };
}

export interface InputSchema {
  product_type: {
    name: "product_type";
    label: string;
    options: { value: ProductType; label: string; training_share: number | null }[];
  };
  numeric: NumericFieldSchema[];
  constraints: { rule: string; fields: string[]; message: string }[];
  reference_input: PredictionInput;
  profile_source: { description: string | null; rows: number | null };
}

export interface HistoryFilters {
  label?: Label;
  product_type?: ProductType;
  min_score?: number;
  max_score?: number;
  date_from?: string;
  date_to?: string;
  model_version?: string;
}
