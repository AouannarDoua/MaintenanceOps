"""Evaluate the trained artifact on the FIXED validation set (DVC ``evaluate`` stage).

Inputs : ``models/model.joblib``, ``models/metadata.json`` (decision threshold),
         ``data/processed/validation.csv``.
Outputs: ``reports/metrics/validation.json`` - metrics, threshold sweep, bootstrap
         confidence intervals and the validation-set hash (candidates may only be
         compared to the champion on the same validation set);
         ``reports/figures/eval_*.png`` - confusion matrix, ROC, PR and calibration.

The test set is never read here.

Usage:
    python -m ml.evaluate
"""

import argparse
import logging
import sys
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.calibration import calibration_curve

from ml.config import METADATA_FILE, MODEL_FILE, MODELS_DIR, PROCESSED_DIR, REPO_ROOT
from ml.features import TARGET
from ml.io_utils import read_json, write_json
from ml.metadata import sha256_file
from ml.metrics import classification_metrics
from ml.preprocess import split_features_target

LOGGER = logging.getLogger(__name__)
METRICS_DIR = REPO_ROOT / "reports" / "metrics"
FIGURES_DIR = REPO_ROOT / "reports" / "figures"
SWEEP_THRESHOLDS = tuple(round(t, 2) for t in np.arange(0.10, 0.91, 0.05))
BOOTSTRAP_METRICS = ("f1_macro", "recall_failure", "precision_failure", "average_precision")


def threshold_sweep(y_true: Any, y_score: Any, thresholds=SWEEP_THRESHOLDS) -> list[dict]:
    """Threshold-dependent metrics for each candidate threshold (descriptive only)."""
    rows = []
    for threshold in thresholds:
        m = classification_metrics(y_true, y_score, threshold)
        rows.append(
            {
                "threshold": threshold,
                "precision_failure": m["precision_failure"],
                "recall_failure": m["recall_failure"],
                "f1_macro": m["f1_macro"],
                "fn": m["confusion_matrix"]["fn"],
                "fp": m["confusion_matrix"]["fp"],
            }
        )
    return rows


def bootstrap_intervals(
    y_true: Any,
    y_score: Any,
    threshold: float,
    n_resamples: int = 1000,
    seed: int = 42,
) -> dict[str, dict[str, float]]:
    """Stratified bootstrap of the validation set: std and 95% interval of key metrics.

    Resampling is done within each class so every replicate keeps exactly the same number
    of failures; it quantifies how much the metrics move with only ~51 positives.
    """
    y_true = np.asarray(y_true).astype(int)
    y_score = np.asarray(y_score, dtype=float)
    rng = np.random.default_rng(seed)
    pos, neg = np.flatnonzero(y_true == 1), np.flatnonzero(y_true == 0)
    samples: dict[str, list[float]] = {k: [] for k in BOOTSTRAP_METRICS}
    for _ in range(n_resamples):
        idx = np.concatenate([rng.choice(pos, len(pos)), rng.choice(neg, len(neg))])
        m = classification_metrics(y_true[idx], y_score[idx], threshold)
        for key in BOOTSTRAP_METRICS:
            samples[key].append(m[key])
    return {
        key: {
            "std": float(np.std(values)),
            "ci95_low": float(np.percentile(values, 2.5)),
            "ci95_high": float(np.percentile(values, 97.5)),
        }
        for key, values in samples.items()
    }


def calibration_summary(y_true: Any, y_score: Any, n_bins: int = 10) -> dict[str, Any]:
    """Reliability curve (quantile bins) and Brier score of a constant-prior baseline."""
    y_true = np.asarray(y_true).astype(int)
    prob_true, prob_pred = calibration_curve(y_true, y_score, n_bins=n_bins, strategy="quantile")
    prior = y_true.mean()
    return {
        "bins": [
            {"mean_predicted": float(p), "observed_rate": float(t)}
            for p, t in zip(prob_pred, prob_true, strict=True)
        ],
        "mean_predicted_score": float(np.mean(y_score)),
        "observed_failure_rate": float(prior),
        "brier_constant_prior": float(np.mean((prior - y_true) ** 2)),
    }


def evaluate(
    model_dir: Path = MODELS_DIR,
    validation_csv: Path = PROCESSED_DIR / "validation.csv",
    metrics_dir: Path = METRICS_DIR,
    figures_dir: Path | None = FIGURES_DIR,
    n_resamples: int = 1000,
) -> dict[str, Any]:
    """Score the served artifact on the validation set and write the evaluation report."""
    model = joblib.load(model_dir / MODEL_FILE)
    metadata = read_json(model_dir / METADATA_FILE)
    threshold = float(metadata["decision_threshold"])
    frame = pd.read_csv(validation_csv)
    x_val, y_val = split_features_target(frame, TARGET)
    scores = model.predict_proba(x_val)[:, 1]

    report = {
        "evaluated_on": "validation",
        "validation_set_sha256": sha256_file(validation_csv),
        "artifact_sha256": metadata["artifact_sha256"],
        "config": metadata["config"],
        "dataset_version": metadata["dataset_version"],
        "decision_threshold": threshold,
        "metrics": classification_metrics(y_val, scores, threshold),
        "bootstrap": bootstrap_intervals(y_val, scores, threshold, n_resamples),
        "threshold_sweep": threshold_sweep(y_val, scores),
        "calibration": calibration_summary(y_val, scores),
    }
    write_json(metrics_dir / "validation.json", report)
    if figures_dir is not None:
        from ml.plots import plot_model_evaluation

        plot_model_evaluation(y_val, scores, threshold, f"{metadata['config']}", figures_dir)
    m = report["metrics"]
    LOGGER.info(
        "validation: f1_macro=%.4f recall=%.4f AP=%.4f brier=%.4f (FN=%d, FP=%d)",
        m["f1_macro"],
        m["recall_failure"],
        m["average_precision"],
        m["brier_score"],
        m["confusion_matrix"]["fn"],
        m["confusion_matrix"]["fp"],
    )
    return report


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    parser = argparse.ArgumentParser(description="Evaluate the trained model on validation.")
    parser.add_argument("--model-dir", type=Path, default=MODELS_DIR)
    parser.add_argument("--validation", type=Path, default=PROCESSED_DIR / "validation.csv")
    parser.add_argument("--metrics-dir", type=Path, default=METRICS_DIR)
    parser.add_argument("--no-figures", action="store_true")
    args = parser.parse_args()
    evaluate(
        args.model_dir,
        args.validation,
        args.metrics_dir,
        None if args.no_figures else FIGURES_DIR,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
