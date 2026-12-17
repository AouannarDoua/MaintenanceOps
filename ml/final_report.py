"""Final, one-time evaluation of the champion on the independent TEST set.

Protocol (docs/PHASE_0_ARCHITECTURE.md, docs/MODEL_SELECTION.md):
* the test split was frozen at the very beginning and never used for training,
  hyper-parameters, threshold, calibration, selection or promotion;
* this script runs only AFTER every selection decision is frozen: ``freeze`` writes
  ``reports/final/selection_freeze.json`` (champion version, artifact SHA-256, decisions
  of the scenarios), then ``evaluate`` scores exactly that artifact once;
* the result is reported, never fed back: no model, threshold or policy is changed after.

Usage:
    python -m ml.final_report freeze --bundle bundle --note "..."
    python -m ml.final_report evaluate --bundle bundle
"""

import argparse
import logging
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import joblib
import pandas as pd

from ml.config import METADATA_FILE, MODEL_FILE, REPO_ROOT, SPLITS_DIR
from ml.evaluate import bootstrap_intervals, calibration_summary, curve_points, score_bands
from ml.features import TARGET
from ml.io_utils import read_json, write_json
from ml.metadata import sha256_file
from ml.metrics import classification_metrics
from ml.prepare_data import enforce_schema
from ml.preprocess import split_features_target

LOGGER = logging.getLogger(__name__)
FINAL_DIR = REPO_ROOT / "reports" / "final"
FREEZE_FILE = "selection_freeze.json"
RESULT_FILE = "test_evaluation.json"


class ProtocolError(RuntimeError):
    """The final evaluation protocol would be violated."""


def freeze(bundle: Path, note: str, out_dir: Path = FINAL_DIR) -> dict[str, Any]:
    """Record the frozen selection BEFORE the test set is read (write-once)."""
    path = out_dir / FREEZE_FILE
    if path.exists():
        raise ProtocolError(f"{path.name} already exists: the selection is already frozen")
    metadata = read_json(bundle / METADATA_FILE)
    sha = sha256_file(bundle / MODEL_FILE)
    if sha != metadata["artifact_sha256"]:
        raise ProtocolError("bundle model.joblib does not match its metadata")
    record = {
        "frozen_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "model_version": metadata.get("model_version"),
        "registry": metadata.get("registry"),
        "mlflow_run_id": metadata.get("mlflow_run_id"),
        "artifact_sha256": sha,
        "config": metadata["config"],
        "dataset_version": metadata["dataset_version"],
        "decision_threshold": metadata["decision_threshold"],
        "note": note,
        "test_set_read_before_freeze": False,
    }
    write_json(path, record)
    return record


def evaluate_on_test(
    bundle: Path,
    test_csv: Path = SPLITS_DIR / "test.csv",
    out_dir: Path = FINAL_DIR,
    n_resamples: int = 1000,
    figures: bool = True,
) -> dict[str, Any]:
    """Score the frozen artifact once on the test set and write the final report."""
    frozen_path, result_path = out_dir / FREEZE_FILE, out_dir / RESULT_FILE
    if not frozen_path.exists():
        raise ProtocolError("selection not frozen: run `freeze` before reading the test set")
    if result_path.exists():
        raise ProtocolError(f"{result_path.name} exists: the test set is evaluated only once")
    frozen = read_json(frozen_path)
    metadata = read_json(bundle / METADATA_FILE)
    if sha256_file(bundle / MODEL_FILE) != frozen["artifact_sha256"]:
        raise ProtocolError("this bundle is not the frozen champion")
    threshold = float(frozen["decision_threshold"])
    if float(metadata["decision_threshold"]) != threshold:
        raise ProtocolError("decision threshold differs from the frozen one")

    model = joblib.load(bundle / MODEL_FILE)
    frame = enforce_schema(pd.read_csv(test_csv))
    x_test, y_test = split_features_target(frame, TARGET)
    scores = model.predict_proba(x_test)[:, 1]
    validation = (
        read_json(bundle / "evaluation.json") if (bundle / "evaluation.json").exists() else {}
    )
    report = {
        "evaluated_on": "test",
        "evaluated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "protocol": "single evaluation after the selection freeze; never used for a decision",
        "frozen_selection": frozen,
        "test_set_sha256": sha256_file(test_csv),
        "artifact_sha256": frozen["artifact_sha256"],
        "decision_threshold": threshold,
        "metrics": classification_metrics(y_test, scores, threshold),
        "bootstrap": bootstrap_intervals(y_test, scores, threshold, n_resamples),
        "calibration": calibration_summary(y_test, scores),
        "curves": curve_points(y_test, scores),
        "score_bands": score_bands(y_test, scores),
        "validation_metrics_of_same_artifact": validation.get("metrics"),
    }
    write_json(result_path, report)
    if figures:
        from ml.plots import plot_calibration, plot_confusion, plot_roc_pr

        name = f"{frozen['model_version']} ({frozen['config']}/{frozen['dataset_version']})"
        fig_dir = out_dir / "figures"
        title = f"Confusion matrix - {name} (TEST, threshold {threshold})"
        plot_confusion(y_test, scores, threshold, title, fig_dir / "test_confusion_matrix.png")
        prevalence = float(y_test.mean())
        plot_roc_pr({name: (y_test, scores)}, fig_dir / "test_roc_pr.png", prevalence)
        plot_calibration({name: (y_test, scores)}, fig_dir / "test_calibration.png")
    return report


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    parser = argparse.ArgumentParser(description="Final evaluation on the test set (once).")
    sub = parser.add_subparsers(dest="command", required=True)
    fr = sub.add_parser("freeze")
    fr.add_argument("--bundle", type=Path, required=True)
    fr.add_argument("--note", required=True)
    ev = sub.add_parser("evaluate")
    ev.add_argument("--bundle", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.command == "freeze":
        result = freeze(args.bundle, args.note)
    else:
        result = evaluate_on_test(args.bundle)["metrics"]
    LOGGER.info("%s", result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
