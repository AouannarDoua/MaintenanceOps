"""Assemble the model bundle served by the API (one directory, immutable in the image).

bundle/
  model.joblib          trained pipeline (copied, byte-identical)
  metadata.json         training metadata + release identity (model_version, MLflow run,
                        registry version) when the bundle is a registered release
  evaluation.json       validation report of THIS artifact (reports/metrics/validation.json)
  selection.json        model selection evidence: phase 3 comparison + phase 4 study summary
  input_profile.json    observed range of each numeric feature in the TRAINING set
  promotion_policy.json frozen promotion policy (validated, JSON: the API needs no YAML)
  manifest.json         sha256 + size of every file above

The API only reads this directory (``MODEL_DIR``). The packaging refuses an evaluation
report that does not describe the packaged artifact.

Usage:
    python -m ml.package [--output bundle]
    python -m ml.package --output var/releases/v2 --registered-version 2 --mlflow-run-id <id>
"""

import argparse
import logging
import shutil
import sys
from pathlib import Path
from typing import Any

import pandas as pd

from ml.config import METADATA_FILE, MODEL_FILE, MODELS_DIR, PROCESSED_DIR, REPO_ROOT
from ml.features import NUMERIC_FEATURES
from ml.io_utils import read_json, write_json
from ml.metadata import sha256_file
from ml.promotion import load_policy

LOGGER = logging.getLogger(__name__)
BUNDLE_DIR = REPO_ROOT / "bundle"
METRICS_DIR = REPO_ROOT / "reports" / "metrics"
BUNDLE_FILES = (
    MODEL_FILE,
    METADATA_FILE,
    "evaluation.json",
    "selection.json",
    "input_profile.json",
    "promotion_policy.json",
)


def input_profile(train_csv: Path) -> dict[str, Any]:
    """Observed min / p01 / median / p99 / max of each numeric feature in the training set."""
    frame = pd.read_csv(train_csv)
    profile = {}
    for name in NUMERIC_FEATURES:
        column = frame[name]
        profile[name] = {
            "min": float(column.min()),
            "p01": float(column.quantile(0.01)),
            "median": float(column.median()),
            "p99": float(column.quantile(0.99)),
            "max": float(column.max()),
        }
    counts = frame["product_type"].value_counts(normalize=True)
    return {
        "source": "training set of the packaged model",
        "rows": int(len(frame)),
        "numeric": profile,
        "product_type_share": {k: float(v) for k, v in counts.items()},
    }


def selection_summary(comparison: dict | None, study: dict | None) -> dict[str, Any]:
    """Model-selection evidence kept with the model (validation set only)."""
    out: dict[str, Any] = {"test_set_used": False}
    if comparison:
        out["comparison"] = {
            k: comparison[k]
            for k in ("dataset_version", "train_rows", "validation_rows", "cv_folds", "threshold")
        }
        out["comparison"]["results"] = [
            {"name": r["name"], "validation": r["validation"], "cv_d1": r["cv_d1"]}
            for r in comparison["results"]
        ]
    if study:
        out["study"] = {
            "decision_threshold": study["decision_threshold"],
            "models": study["models"],
            "paired_bootstrap_rf_minus_xgb": study["paired_bootstrap_rf_minus_xgb"],
            "oof_threshold_on_d1": {
                name: {k: v for k, v in item.items() if k != "validation_metrics_at_oof_threshold"}
                for name, item in study["oof_threshold_on_d1"].items()
            },
            "false_negatives_by_mode": {
                name: analysis["false_negatives"]["by_failure_mode"]
                for name, analysis in study["error_analysis"].items()
            },
        }
    return out


def package(
    model_dir: Path = MODELS_DIR,
    metrics_dir: Path = METRICS_DIR,
    train_csv: Path = PROCESSED_DIR / "train.csv",
    policy_path: Path = REPO_ROOT / "promotion_policy.yaml",
    output_dir: Path = BUNDLE_DIR,
    registered_version: str | None = None,
    mlflow_run_id: str | None = None,
) -> dict[str, Any]:
    """Build the bundle directory and return its manifest.

    For a registered release, ``registered_version`` (Model Registry version number) and
    ``mlflow_run_id`` are written into the bundle's ``metadata.json``: the API then serves
    ``model_version = v<N>`` (source ``registry``). The artifact itself is never modified.
    """
    if (registered_version is None) != (mlflow_run_id is None):
        raise ValueError("a registered release needs both registered_version and mlflow_run_id")
    metadata = read_json(model_dir / METADATA_FILE)
    evaluation = read_json(metrics_dir / "validation.json")
    artifact_sha = sha256_file(model_dir / MODEL_FILE)
    if artifact_sha != metadata["artifact_sha256"]:
        raise ValueError("model.joblib does not match metadata.json (artifact_sha256)")
    if evaluation.get("artifact_sha256") != artifact_sha:
        raise ValueError("validation.json was produced for another artifact: re-run evaluate")
    if "curves" not in evaluation or "score_bands" not in evaluation:
        raise ValueError("validation.json is missing curves / score bands: re-run evaluate")

    def optional(name: str) -> dict | None:
        path = metrics_dir / name
        return read_json(path) if path.exists() else None

    output_dir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(model_dir / MODEL_FILE, output_dir / MODEL_FILE)
    if registered_version is None:
        shutil.copyfile(model_dir / METADATA_FILE, output_dir / METADATA_FILE)
    else:
        from ml.tracking import REGISTERED_MODEL, version_label

        release = {
            **metadata,
            "model_version": version_label(registered_version),
            "mlflow_run_id": mlflow_run_id,
            "registry": {"registered_model": REGISTERED_MODEL, "version": registered_version},
        }
        write_json(output_dir / METADATA_FILE, release)
    write_json(output_dir / "promotion_policy.json", load_policy(policy_path).model_dump())
    write_json(output_dir / "evaluation.json", evaluation)
    write_json(
        output_dir / "selection.json",
        selection_summary(optional("model_comparison.json"), optional("evaluation_study.json")),
    )
    write_json(output_dir / "input_profile.json", input_profile(train_csv))

    manifest = {
        "bundle_version": 1,
        "artifact_sha256": artifact_sha,
        "model_version": read_json(output_dir / METADATA_FILE).get("model_version"),
        "files": {
            name: {
                "sha256": sha256_file(output_dir / name),
                "bytes": (output_dir / name).stat().st_size,
            }
            for name in BUNDLE_FILES
        },
    }
    write_json(output_dir / "manifest.json", manifest)
    LOGGER.info("bundle written to %s (%d files)", output_dir, len(BUNDLE_FILES) + 1)
    return manifest


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    parser = argparse.ArgumentParser(description="Assemble the model bundle served by the API.")
    parser.add_argument("--model-dir", type=Path, default=MODELS_DIR)
    parser.add_argument("--metrics-dir", type=Path, default=METRICS_DIR)
    parser.add_argument("--train", type=Path, default=PROCESSED_DIR / "train.csv")
    parser.add_argument("--output", type=Path, default=BUNDLE_DIR)
    parser.add_argument("--registered-version", help="Model Registry version (release)")
    parser.add_argument("--mlflow-run-id", help="MLflow run of the registered version")
    args = parser.parse_args()
    package(
        args.model_dir,
        args.metrics_dir,
        args.train,
        output_dir=args.output,
        registered_version=args.registered_version,
        mlflow_run_id=args.mlflow_run_id,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
