"""Model comparison study (phase 3): LogisticRegression vs RandomForest vs XGBoost.

Each architecture is evaluated with and without the physics features (``PhysicsFeatures``):

* 5-fold stratified cross-validation on D1 (mean +/- std): more stable than a single
  split with ~51 failures;
* fit on the whole of D1, scored on the FIXED validation set.

The test set is never loaded here. The decision threshold is the default 0.5 for every
model (no tuning on validation, which would make validation scores optimistic).

Usage:
    python -m ml.compare_models
"""

import argparse
import logging
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.model_selection import StratifiedKFold

from ml.config import REPO_ROOT, SPLITS_DIR, TRAIN_DIR, load_params
from ml.features import TARGET
from ml.io_utils import read_json, write_json
from ml.metrics import classification_metrics
from ml.preprocess import build_pipeline, split_features_target

LOGGER = logging.getLogger(__name__)
REPORT_DIR = REPO_ROOT / "reports" / "metrics"
CV_FOLDS = 5
SUMMARY_METRICS = (
    "f1_macro",
    "recall_failure",
    "precision_failure",
    "f1_failure",
    "average_precision",
    "roc_auc",
    "balanced_accuracy",
)


def candidate_configs(seed: int, rf_params: dict[str, Any]) -> list[dict[str, Any]]:
    """Architectures and hyperparameters of the study (RF = configuration C1 from params)."""
    base = [
        # sklearn 1.10 deprecates C in favour of alpha = 1 / C (alpha=1.0 <=> C=1.0).
        ("LogisticRegression", {"alpha": 1.0, "class_weight": "balanced", "random_state": seed}),
        ("RandomForestClassifier", rf_params),
        (
            "XGBClassifier",
            {"n_estimators": 200, "max_depth": 4, "learning_rate": 0.1, "random_state": seed},
        ),
    ]
    return [
        {
            "name": f"{arch}{'+physics' if engineered else ''}",
            "architecture": arch,
            "params": params,
            "engineered": engineered,
        }
        for arch, params in base
        for engineered in (False, True)
    ]


def cross_validate(candidate: dict[str, Any], x: pd.DataFrame, y: pd.Series, seed: int) -> dict:
    """Stratified k-fold CV; returns mean and std of every summary metric."""
    folds = StratifiedKFold(n_splits=CV_FOLDS, shuffle=True, random_state=seed)
    per_fold = []
    for train_idx, test_idx in folds.split(x, y):
        model = build_pipeline(
            candidate["architecture"],
            candidate["params"],
            candidate["engineered"],
            y.iloc[train_idx],
        )
        model.fit(x.iloc[train_idx], y.iloc[train_idx])
        scores = model.predict_proba(x.iloc[test_idx])[:, 1]
        per_fold.append(classification_metrics(y.iloc[test_idx], scores))
    return {
        metric: {
            "mean": float(np.mean([f[metric] for f in per_fold])),
            "std": float(np.std([f[metric] for f in per_fold])),
        }
        for metric in SUMMARY_METRICS
    }


def evaluate_candidate(
    candidate: dict[str, Any],
    train: tuple[pd.DataFrame, pd.Series],
    validation: tuple[pd.DataFrame, pd.Series],
    seed: int,
) -> dict[str, Any]:
    """CV on D1 + fit on D1 / score on the fixed validation set."""
    x_train, y_train = train
    x_val, y_val = validation
    cv = cross_validate(candidate, x_train, y_train, seed)
    model = build_pipeline(
        candidate["architecture"], candidate["params"], candidate["engineered"], y_train
    )
    start = time.perf_counter()
    model.fit(x_train, y_train)
    fit_seconds = time.perf_counter() - start
    val_metrics = classification_metrics(y_val, model.predict_proba(x_val)[:, 1])
    LOGGER.info(
        "%-32s val f1_macro=%.3f recall=%.3f AP=%.3f | cv f1_macro=%.3f+/-%.3f",
        candidate["name"],
        val_metrics["f1_macro"],
        val_metrics["recall_failure"],
        val_metrics["average_precision"],
        cv["f1_macro"]["mean"],
        cv["f1_macro"]["std"],
    )
    return {
        **candidate,
        "fit_seconds": round(fit_seconds, 3),
        "cv_d1": cv,
        "validation": val_metrics,
    }


def to_markdown(results: list[dict[str, Any]]) -> str:
    """Comparison table (validation set + CV on D1)."""
    lines = [
        "| Model | Val F1 macro | Val recall (failure) | Val precision (failure) | Val AP | "
        "Val ROC-AUC | FN / TP / FP | CV F1 macro (D1) | CV AP (D1) | Fit (s) |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in results:
        v, cv, cm = r["validation"], r["cv_d1"], r["validation"]["confusion_matrix"]
        lines.append(
            f"| {r['name']} | {v['f1_macro']:.3f} | {v['recall_failure']:.3f} | "
            f"{v['precision_failure']:.3f} | {v['average_precision']:.3f} | {v['roc_auc']:.3f} | "
            f"{cm['fn']} / {cm['tp']} / {cm['fp']} | "
            f"{cv['f1_macro']['mean']:.3f} ± {cv['f1_macro']['std']:.3f} | "
            f"{cv['average_precision']['mean']:.3f} ± {cv['average_precision']['std']:.3f} | "
            f"{r['fit_seconds']:.2f} |"
        )
    return "\n".join(lines) + "\n"


def run(
    train_csv: Path = TRAIN_DIR / "train.csv",
    validation_csv: Path = SPLITS_DIR / "validation.csv",
    report_dir: Path = REPORT_DIR,
) -> list[dict[str, Any]]:
    """Run the full comparison and write JSON + Markdown reports."""
    params = load_params()
    train = split_features_target(pd.read_csv(train_csv), TARGET)
    validation = split_features_target(pd.read_csv(validation_csv), TARGET)
    manifest_path = train_csv.parent / "manifest.json"
    dataset_version = (
        read_json(manifest_path)["dataset_version"] if manifest_path.exists() else None
    )

    rf_params = params.model.model_dump(exclude={"config_name", "architecture"})
    results = [
        evaluate_candidate(c, train, validation, params.seed)
        for c in candidate_configs(params.seed, rf_params)
    ]
    write_json(
        report_dir / "model_comparison.json",
        {
            "dataset_version": dataset_version,
            "train_rows": int(len(train[0])),
            "validation_rows": int(len(validation[0])),
            "validation_failures": int(validation[1].sum()),
            "cv_folds": CV_FOLDS,
            "seed": params.seed,
            "threshold": 0.5,
            "test_set_used": False,
            "results": results,
        },
    )
    path = report_dir / "model_comparison.md"
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(to_markdown(results))
    return results


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    parser = argparse.ArgumentParser(description="Compare LR, RF and XGBoost on D1 / validation.")
    parser.add_argument("--train", type=Path, default=TRAIN_DIR / "train.csv")
    parser.add_argument("--validation", type=Path, default=SPLITS_DIR / "validation.csv")
    parser.add_argument("--report-dir", type=Path, default=REPORT_DIR)
    args = parser.parse_args()
    run(args.train, args.validation, args.report_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
