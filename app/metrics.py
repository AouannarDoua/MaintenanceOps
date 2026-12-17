"""Prometheus instrumentation (scraped on ``GET /metrics``).

One registry per application instance (no global state, so tests can build several apps).
Label values are bounded: ``route`` is the route TEMPLATE (``/predictions``), never the raw
path, and unknown paths are grouped under ``unmatched``. Metric names are part of the
contract with the monitoring stack (docs/DEVOPS_HANDOFF.md §11).
"""

from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
)

LATENCY_BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5)
SCORE_BUCKETS = (0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0)
FAILURE_REASONS = ("model_not_ready", "internal_error")
PREDICTION_LABELS = ("normal", "failure_risk")
KNOWN_FIELDS = (
    "product_type",
    "air_temperature",
    "process_temperature",
    "rotational_speed",
    "torque",
    "tool_wear",
)


def field_label(field: str) -> str:
    """Bounded label for a rejected field (unknown or nested names -> ``other``)."""
    return field if field in KNOWN_FIELDS else "other"


class AppMetrics:
    content_type = CONTENT_TYPE_LATEST

    def __init__(self) -> None:
        self.registry = CollectorRegistry()
        r = self.registry
        self.http_requests = Counter(
            "http_requests_total",
            "HTTP requests by method, route template and status code.",
            ["method", "route", "status"],
            registry=r,
        )
        self.http_duration = Histogram(
            "http_request_duration_seconds",
            "HTTP request duration (until response headers) by method and route template.",
            ["method", "route"],
            buckets=LATENCY_BUCKETS,
            registry=r,
        )
        self.predictions = Counter(
            "predictions_total",
            "Successful predictions by predicted label and model version.",
            ["label", "model_version"],
            registry=r,
        )
        self.risk_score = Histogram(
            "prediction_risk_score",
            "Distribution of returned risk scores (uncalibrated).",
            buckets=SCORE_BUCKETS,
            registry=r,
        )
        self.inference_duration = Histogram(
            "model_inference_duration_seconds",
            "Time spent in the model only (predict_proba).",
            buckets=LATENCY_BUCKETS,
            registry=r,
        )
        self.invalid_predictions = Counter(
            "invalid_predictions_total",
            "Prediction requests rejected by input validation (HTTP 422).",
            registry=r,
        )
        self.invalid_prediction_fields = Counter(
            "invalid_prediction_fields_total",
            "Fields named in rejected prediction requests (422), by field (bounded set).",
            ["field"],
            registry=r,
        )
        self.prediction_failures = Counter(
            "prediction_failures_total",
            "Prediction requests that could not be served, by reason.",
            ["reason"],
            registry=r,
        )
        self.out_of_range_inputs = Counter(
            "prediction_out_of_range_inputs_total",
            "Valid inputs outside the range observed in training (extrapolation), by field.",
            ["field"],
            registry=r,
        )
        self.storage_failures = Counter(
            "prediction_storage_failures_total",
            "Predictions returned to the client but not written to the history.",
            registry=r,
        )
        self.model_loaded = Gauge(
            "model_loaded", "1 if a verified model bundle is loaded, else 0.", registry=r
        )
        self.model_info = Gauge(
            "model_info",
            "Constant 1, labelled with the identity of the loaded model.",
            ["model_version", "config", "artifact_sha256", "mlflow_run_id", "git_commit"],
            registry=r,
        )
        self.app_info = Gauge(
            "app_info",
            "Constant 1, labelled with the application version and Git commit.",
            ["version", "git_sha"],
            registry=r,
        )
        self.model_load_duration = Gauge(
            "model_load_duration_seconds", "Bundle verification + loading time.", registry=r
        )

    def initialise(self, model_version: str | None) -> None:
        """Create every bounded series at 0 so that rate() / increase() work from start."""
        for reason in FAILURE_REASONS:
            self.prediction_failures.labels(reason)
        for field in KNOWN_FIELDS:
            self.invalid_prediction_fields.labels(field)
        if model_version is not None:
            for label in PREDICTION_LABELS:
                self.predictions.labels(label, model_version)

    def render(self) -> bytes:
        return generate_latest(self.registry)
