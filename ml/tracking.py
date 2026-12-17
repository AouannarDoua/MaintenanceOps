"""MLflow tracking and Model Registry: runs, registered versions and aliases.

Tracking server: ``MLFLOW_TRACKING_URI`` (default ``http://127.0.0.1:5000``, the local
server described in docs/MLFLOW.md; later the shared server deployed by DevOps).

Names
  experiment        ``maintenanceops-training``
  registered model  ``maintenanceops-failure-classifier``
  aliases           ``candidate`` - accepted by the frozen policy, packaged, waiting for
                                    its deployment smoke test;
                    ``champion``  - the version served in production, moved ONLY after a
                                    passing smoke test of that exact version and artifact.

Every training run carries the traceability tags (Git commit, DVC hash of the training
data, MD5 of ``dvc.lock`` and ``params.yaml``, artifact and validation-set SHA-256) and
the artifacts needed to rebuild or audit it. A registered version's source is the run's
``artifact/`` directory: the exact ``model.joblib`` + ``metadata.json`` served by the
API, verified by SHA-256 whenever a version is fetched.

This module records and retrieves; it never decides a promotion (``ml.promotion``).

Usage:
    python -m ml.tracking show
    python -m ml.tracking fetch --alias champion --dst var/champion
"""

import argparse
import json
import logging
import os
import sys
import tempfile
from pathlib import Path
from typing import Any

from ml.config import METADATA_FILE, MODEL_FILE, REPO_ROOT
from ml.io_utils import read_json
from ml.metadata import md5_file, sha256_file

LOGGER = logging.getLogger(__name__)

DEFAULT_TRACKING_URI = "http://127.0.0.1:5000"
EXPERIMENT = "maintenanceops-training"
REGISTERED_MODEL = "maintenanceops-failure-classifier"
CHAMPION = "champion"
CANDIDATE = "candidate"
ALIASES = (CHAMPION, CANDIDATE)
ARTIFACT_DIR = "artifact"
EVALUATION_ARTIFACT = "evaluation/validation.json"
SCALAR_METRICS = (
    "accuracy",
    "balanced_accuracy",
    "precision_failure",
    "recall_failure",
    "f1_failure",
    "f1_macro",
    "roc_auc",
    "average_precision",
    "brier_score",
)


class TrackingError(RuntimeError):
    """Inconsistent tracking state (wrong artifact, missing run, failed smoke test...)."""


def version_label(version: str | int) -> str:
    """Model version label served by the API for a registry version (``v3``)."""
    return f"v{version}"


def tracking_uri() -> str:
    return os.environ.get("MLFLOW_TRACKING_URI", DEFAULT_TRACKING_URI)


def get_client():
    """MLflow client bound to :func:`tracking_uri` (imported lazily: MLflow is heavy)."""
    import mlflow
    from mlflow import MlflowClient

    uri = tracking_uri()
    mlflow.set_tracking_uri(uri)
    return MlflowClient(tracking_uri=uri)


# --------------------------------------------------------------------------- run content


def run_params(metadata: dict[str, Any]) -> dict[str, str]:
    """Flat, string-valued parameters of a training run."""
    params = {
        "config": metadata["config"],
        "architecture": metadata["architecture"],
        "dataset_version": metadata["dataset_version"],
        "decision_threshold": metadata["decision_threshold"],
        "feature_engineering": (metadata.get("feature_engineering") or {}).get("enabled"),
        "train_rows": metadata.get("train_rows"),
        "train_failures": metadata.get("train_failures"),
    }
    params.update({f"model.{k}": v for k, v in metadata["params"].items()})
    return {k: str(v) for k, v in params.items()}


def run_metrics(
    evaluation: dict[str, Any], metadata: dict[str, Any], benchmark: dict[str, Any] | None
) -> dict[str, float]:
    """Validation metrics (with bootstrap 95% bounds), confusion matrix and resources."""
    m = evaluation["metrics"]
    metrics = {f"val_{k}": float(m[k]) for k in SCALAR_METRICS if k in m}
    metrics.update({f"val_{k}": float(v) for k, v in m["confusion_matrix"].items()})
    for name, interval in (evaluation.get("bootstrap") or {}).items():
        if isinstance(interval, dict) and "ci95_low" in interval:
            metrics[f"val_{name}_ci95_low"] = float(interval["ci95_low"])
            metrics[f"val_{name}_ci95_high"] = float(interval["ci95_high"])
    metrics["training_duration_seconds"] = float(metadata["training_duration_seconds"])
    metrics["artifact_size_bytes"] = float(metadata["artifact_size_bytes"])
    if benchmark is not None:
        metrics["bench_inference_p95_ms"] = float(
            benchmark["inference"]["single_row_latency"]["p95_ms"]
        )
        metrics["bench_cold_start_median_s"] = float(
            benchmark["cold_start"]["cold_start_seconds"]["median"]
        )
        metrics["bench_peak_memory_mib"] = float(
            benchmark["cold_start"]["memory_mib_median"]["peak_during_inference"]
        )
    return metrics


def trace_tags(
    metadata: dict[str, Any], evaluation: dict[str, Any], repo_root: Path = REPO_ROOT
) -> dict[str, str]:
    """Links dataset <-> configuration <-> code <-> run <-> artifact."""

    def md5_or_none(name: str) -> str | None:
        path = repo_root / name
        return md5_file(path) if path.is_file() else None

    tags = {
        "git_commit": metadata.get("git_commit"),
        "git_dirty": metadata.get("git_dirty"),
        "dvc_train_data_md5": metadata.get("dvc_hash"),
        "dvc_lock_md5": md5_or_none("dvc.lock"),
        "params_yaml_md5": md5_or_none("params.yaml"),
        "train_data_sha256": metadata.get("train_data_sha256"),
        "dataset_version": metadata.get("dataset_version"),
        "config": metadata.get("config"),
        "artifact_sha256": metadata["artifact_sha256"],
        "validation_set_sha256": evaluation.get("validation_set_sha256"),
        "evaluated_on": evaluation.get("evaluated_on"),
    }
    return {k: str(v) for k, v in tags.items() if v is not None}


def _check_run_inputs(metadata: dict[str, Any], evaluation: dict[str, Any], model_dir: Path):
    if sha256_file(model_dir / MODEL_FILE) != metadata["artifact_sha256"]:
        raise TrackingError("model.joblib does not match metadata.json (artifact_sha256)")
    if evaluation.get("artifact_sha256") != metadata["artifact_sha256"]:
        raise TrackingError("the evaluation report describes another artifact")
    if evaluation.get("evaluated_on") != "validation":
        raise TrackingError("training runs are evaluated on the validation set only")


def log_training_run(
    model_dir: Path,
    evaluation_path: Path,
    *,
    run_name: str | None = None,
    benchmark_path: Path | None = None,
    report_files: list[Path] | None = None,
    tags: dict[str, str] | None = None,
    repo_root: Path = REPO_ROOT,
) -> str:
    """Log a trained candidate (params, metrics, traceability tags, artifacts); return run id."""
    import mlflow

    metadata = read_json(model_dir / METADATA_FILE)
    evaluation = read_json(evaluation_path)
    _check_run_inputs(metadata, evaluation, model_dir)
    benchmark = read_json(benchmark_path) if benchmark_path else None
    if (
        benchmark is not None
        and benchmark["artifact"].get("artifact_sha256") != metadata["artifact_sha256"]
    ):
        raise TrackingError("the benchmark report describes another artifact")

    get_client()
    mlflow.set_experiment(EXPERIMENT)
    name = run_name or (
        f"{metadata['config']}-{metadata['dataset_version']}-{metadata['artifact_sha256'][:8]}"
    )
    with mlflow.start_run(run_name=name) as run:
        mlflow.log_params(run_params(metadata))
        mlflow.log_metrics(run_metrics(evaluation, metadata, benchmark))
        mlflow.set_tags({**trace_tags(metadata, evaluation, repo_root), **(tags or {})})
        mlflow.log_artifact(str(model_dir / MODEL_FILE), ARTIFACT_DIR)
        mlflow.log_artifact(str(model_dir / METADATA_FILE), ARTIFACT_DIR)
        mlflow.log_artifact(str(evaluation_path), "evaluation")
        if benchmark_path:
            mlflow.log_artifact(str(benchmark_path), "benchmark")
        for path in report_files or []:
            if path.is_file():
                mlflow.log_artifact(str(path), "reports")
        for config_file in ("params.yaml", "dvc.lock", "promotion_policy.yaml"):
            if (repo_root / config_file).is_file():
                mlflow.log_artifact(str(repo_root / config_file), "config")
    LOGGER.info("logged run %s (%s)", run.info.run_id, name)
    return run.info.run_id


def record_decision(run_id: str, decision: dict[str, Any]) -> None:
    """Attach a promotion decision to its run (accepted AND rejected candidates)."""
    import mlflow

    client = get_client()
    status = "accepted" if decision["promote"] else "rejected"
    client.set_tag(run_id, "promotion_status", status)
    client.set_tag(run_id, "policy_version", str(decision["policy_version"]))
    client.set_tag(run_id, "failed_checks", ",".join(decision["failed_checks"]) or "none")
    client.set_tag(run_id, "champion_present", str(decision["champion_present"]))
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "promotion_decision.json"
        path.write_text(json.dumps(decision, indent=2), encoding="utf-8")
        mlflow.MlflowClient(tracking_uri()).log_artifact(run_id, str(path), "promotion")
    LOGGER.info("run %s: promotion %s", run_id, status)


def log_bundle(run_id: str, bundle_dir: Path) -> None:
    """Store the packaged release bundle with its run (what the CD deploys)."""
    client = get_client()
    client.log_artifacts(run_id, str(bundle_dir), "bundle")


# ------------------------------------------------------------------------------ registry


def register_version(run_id: str) -> str:
    """Register an ACCEPTED run's artifact as a new model version; return its number."""
    client = get_client()
    run = client.get_run(run_id)
    if run.data.tags.get("promotion_status") != "accepted":
        raise TrackingError(f"run {run_id} is not an accepted candidate: not registered")
    from mlflow.exceptions import MlflowException

    try:
        client.get_registered_model(REGISTERED_MODEL)
    except MlflowException:
        client.create_registered_model(
            REGISTERED_MODEL,
            description="AI4I 2020 machine-failure classifier (risk score, not calibrated).",
        )
    keep = ("artifact_sha256", "config", "dataset_version", "git_commit", "dvc_train_data_md5")
    version = client.create_model_version(
        REGISTERED_MODEL,
        source=f"{run.info.artifact_uri}/{ARTIFACT_DIR}",
        run_id=run_id,
        tags={
            **{k: run.data.tags[k] for k in keep if k in run.data.tags},
            "promotion_status": "accepted",
        },
    )
    LOGGER.info("registered %s version %s (run %s)", REGISTERED_MODEL, version.version, run_id)
    return str(version.version)


def alias_version(alias: str):
    """The model version behind ``alias``, or ``None`` when the alias is not set."""
    from mlflow.exceptions import MlflowException

    try:
        return get_client().get_model_version_by_alias(REGISTERED_MODEL, alias)
    except MlflowException:
        return None


def set_candidate(version: str) -> None:
    get_client().set_registered_model_alias(REGISTERED_MODEL, CANDIDATE, version)


def set_champion(version: str, smoke_report: dict[str, Any], expected_sha256: str) -> None:
    """Move ``champion`` to ``version`` only after a passing smoke test of that exact model.

    The smoke report (``scripts/smoke_test.py`` JSON output) must pass entirely and must
    have checked the version label and artifact SHA-256 that are being promoted.
    """
    client = get_client()
    mv = client.get_model_version(REGISTERED_MODEL, version)
    if mv.tags.get("artifact_sha256") != expected_sha256:
        raise TrackingError("the version's artifact SHA-256 differs from the deployed one")
    if not smoke_report.get("ok"):
        raise TrackingError("smoke test failed: champion unchanged")
    checked = {c["name"]: c for c in smoke_report.get("checks", [])}
    expected = {
        "expected model version served": f"served {version_label(version)},",
        "expected artifact served": f"served {expected_sha256},",
    }
    for name, served in expected.items():
        check = checked.get(name)
        if not (check and check["ok"] and str(check.get("detail", "")).startswith(served)):
            raise TrackingError(f"smoke test did not verify '{name}' for this version")
    client.set_registered_model_alias(REGISTERED_MODEL, CHAMPION, version)
    client.set_model_version_tag(REGISTERED_MODEL, version, "deployment_smoke_test", "passed")
    candidate = alias_version(CANDIDATE)
    if candidate is not None and str(candidate.version) == str(version):
        client.delete_registered_model_alias(REGISTERED_MODEL, CANDIDATE)
    LOGGER.info("champion -> version %s", version)


def fetch_version(dst: Path, alias: str | None = None, version: str | None = None) -> Path:
    """Download a registered version's artifact and verify its SHA-256 against the registry."""
    import mlflow

    client = get_client()
    if (alias is None) == (version is None):
        raise ValueError("give exactly one of alias / version")
    mv = (
        client.get_model_version_by_alias(REGISTERED_MODEL, alias)
        if alias
        else client.get_model_version(REGISTERED_MODEL, version)
    )
    dst.mkdir(parents=True, exist_ok=True)
    local = Path(
        mlflow.artifacts.download_artifacts(
            f"models:/{REGISTERED_MODEL}/{mv.version}", dst_path=str(dst)
        )
    )
    if sha256_file(local / MODEL_FILE) != mv.tags.get("artifact_sha256"):
        raise TrackingError(f"version {mv.version}: downloaded artifact SHA-256 mismatch")
    return local


def champion_evaluation() -> dict[str, Any] | None:
    """Validation report of the current champion (for the non-regression rule), or None."""
    import mlflow

    champion = alias_version(CHAMPION)
    if champion is None:
        return None
    get_client()
    with tempfile.TemporaryDirectory() as tmp:
        path = mlflow.artifacts.download_artifacts(
            run_id=champion.run_id, artifact_path=EVALUATION_ARTIFACT, dst_path=tmp
        )
        evaluation = read_json(Path(path))
    if evaluation.get("artifact_sha256") != champion.tags.get("artifact_sha256"):
        raise TrackingError("champion evaluation does not describe the champion artifact")
    return evaluation


def registry_summary() -> dict[str, Any]:
    """Versions, aliases and promotion tags of the registered model (JSON-friendly)."""
    client = get_client()
    versions = client.search_model_versions(f"name='{REGISTERED_MODEL}'")
    aliases = {}
    for alias in ALIASES:
        mv = alias_version(alias)
        aliases[alias] = None if mv is None else str(mv.version)
    return {
        "tracking_uri": tracking_uri(),
        "registered_model": REGISTERED_MODEL,
        "aliases": aliases,
        "versions": [
            {
                "version": str(v.version),
                "run_id": v.run_id,
                "status": v.status,
                "tags": dict(v.tags),
            }
            for v in sorted(versions, key=lambda v: int(v.version))
        ],
    }


def main(argv: list[str] | None = None) -> int:
    # MLflow prints non-ASCII characters; a redirected Windows console is cp1252.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    parser = argparse.ArgumentParser(description="MLflow registry helpers.")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("show", help="registered versions and aliases (JSON)")
    fetch = sub.add_parser("fetch", help="download and verify a registered version")
    group = fetch.add_mutually_exclusive_group(required=True)
    group.add_argument("--alias", choices=ALIASES)
    group.add_argument("--version")
    fetch.add_argument("--dst", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.command == "show":
        print(json.dumps(registry_summary(), indent=2))
    else:
        path = fetch_version(args.dst, alias=args.alias, version=args.version)
        print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
