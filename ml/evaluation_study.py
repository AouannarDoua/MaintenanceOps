"""Phase 4 evaluation study (validation set only, test set never loaded).

Compares, on the fixed validation set and at the same decision threshold:

* DummyClassifier baselines (``most_frequent`` and ``stratified``);
* LogisticRegression + physics features (linear baseline);
* RandomForest C1 + physics features - the trained artifact ``models/model.joblib``;
* XGBoost + physics features (best model of the phase 3 study);
* RandomForest C1 + physics + sigmoid calibration (informational: calibration study).

Also produces: decision-threshold sweeps, a threshold chosen WITHOUT validation data
(out-of-fold predictions on D1), stratified bootstrap intervals, a paired bootstrap of
RF - XGB differences, and the false-negative / false-positive analysis of the served
model (failure-mode flags joined by ``udi`` for analysis only, never as features).

Usage:
    python -m ml.evaluation_study
"""

import argparse
import logging
import sys
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.calibration import CalibratedClassifierCV
from sklearn.dummy import DummyClassifier
from sklearn.model_selection import StratifiedKFold, cross_val_predict

from ml.config import MODEL_FILE, MODELS_DIR, PROCESSED_DIR, RAW_CSV, REPO_ROOT, load_params
from ml.evaluate import bootstrap_intervals, calibration_summary, threshold_sweep
from ml.features import LEAKAGE_COLUMNS, RENAME_MAP, TARGET
from ml.io_utils import write_json
from ml.metrics import classification_metrics
from ml.preprocess import build_pipeline, split_features_target

LOGGER = logging.getLogger(__name__)
REPORT_PATH = REPO_ROOT / "reports" / "metrics" / "evaluation_study.json"
FIGURES_DIR = REPO_ROOT / "reports" / "figures"
XGB_PARAMS = {"n_estimators": 200, "max_depth": 4, "learning_rate": 0.1, "random_state": 42}
OSF_LIMITS = {"L": 11000.0, "M": 12000.0, "H": 13000.0}


def oof_threshold(model_factory, x: pd.DataFrame, y: pd.Series, seed: int) -> dict[str, Any]:
    """Pick the F1-macro-optimal threshold on out-of-fold predictions of the TRAINING set."""
    folds = StratifiedKFold(n_splits=5, shuffle=True, random_state=seed)
    scores = cross_val_predict(model_factory(), x, y, cv=folds, method="predict_proba")[:, 1]
    grid = np.round(np.arange(0.05, 0.96, 0.01), 2)
    f1 = [classification_metrics(y, scores, float(t))["f1_macro"] for t in grid]
    best = float(grid[int(np.argmax(f1))])
    return {
        "threshold": best,
        "oof_f1_macro_at_best": float(max(f1)),
        "oof_f1_macro_at_0_5": float(f1[list(grid).index(0.5)]),
    }


def paired_bootstrap(
    y: Any, score_a: Any, score_b: Any, threshold: float, n: int = 1000, seed: int = 42
) -> dict:
    """Bootstrap of metric differences A - B on the SAME resampled rows."""
    y, score_a, score_b = np.asarray(y).astype(int), np.asarray(score_a), np.asarray(score_b)
    rng = np.random.default_rng(seed)
    pos, neg = np.flatnonzero(y == 1), np.flatnonzero(y == 0)
    diffs: dict[str, list[float]] = {"f1_macro": [], "recall_failure": [], "average_precision": []}
    for _ in range(n):
        idx = np.concatenate([rng.choice(pos, len(pos)), rng.choice(neg, len(neg))])
        a = classification_metrics(y[idx], score_a[idx], threshold)
        b = classification_metrics(y[idx], score_b[idx], threshold)
        for key in diffs:
            diffs[key].append(a[key] - b[key])
    return {
        key: {
            "mean_diff": float(np.mean(v)),
            "ci95_low": float(np.percentile(v, 2.5)),
            "ci95_high": float(np.percentile(v, 97.5)),
            "share_a_better": float(np.mean(np.asarray(v) > 0)),
        }
        for key, v in diffs.items()
    }


def mechanism_flags(frame: pd.DataFrame) -> pd.DataFrame:
    """Documented generation mechanisms (true / near-threshold) for error analysis."""
    temp_diff = frame["process_temperature"] - frame["air_temperature"]
    power = frame["torque"] * frame["rotational_speed"] * 2 * np.pi / 60
    strain = frame["tool_wear"] * frame["torque"]
    osf_limit = frame["product_type"].map(OSF_LIMITS)
    return pd.DataFrame(
        {
            "hdf_rule": (temp_diff < 8.6) & (frame["rotational_speed"] < 1380),
            "pwf_rule": (power < 3500) | (power > 9000),
            "osf_rule": strain > osf_limit,
            "twf_window": frame["tool_wear"].between(200, 240),
            "near_hdf": (temp_diff < 9.1) & (frame["rotational_speed"] < 1450),
            "near_pwf": (power < 3850) | (power > 8100),
            "near_osf": strain > 0.9 * osf_limit,
        },
        index=frame.index,
    )


def error_analysis(
    validation: pd.DataFrame, scores: np.ndarray, threshold: float, raw: pd.DataFrame
) -> dict:
    """Describe false negatives and false positives of one model."""
    flags = raw.rename(columns=RENAME_MAP)[["udi", *LEAKAGE_COLUMNS]]
    data = validation.merge(flags, on="udi", how="left", validate="one_to_one")
    data["score"] = scores
    data["pred"] = (scores >= threshold).astype(int)
    mech = mechanism_flags(data)

    fn = data[(data[TARGET] == 1) & (data["pred"] == 0)]
    fp = data[(data[TARGET] == 0) & (data["pred"] == 1)]
    tp = data[(data[TARGET] == 1) & (data["pred"] == 1)]

    def modes(row: Any) -> str:  # works for a Series (apply) and a namedtuple (itertuples)
        active = [m.upper() for m in LEAKAGE_COLUMNS if getattr(row, m) == 1]
        return "+".join(active) if active else "no mode flagged"

    fn_by_mode = fn.apply(modes, axis=1).value_counts().to_dict()
    all_by_mode = data[data[TARGET] == 1].apply(modes, axis=1).value_counts().to_dict()
    near_any = mech.loc[fp.index, ["near_hdf", "near_pwf", "near_osf"]].any(axis=1)
    return {
        "false_negatives": {
            "count": int(len(fn)),
            "by_failure_mode": {k: int(v) for k, v in fn_by_mode.items()},
            "failures_by_mode_in_validation": {k: int(v) for k, v in all_by_mode.items()},
            "rows": [
                {
                    "udi": int(r.udi),
                    "product_type": r.product_type,
                    "failure_mode": modes(r),
                    "score": round(float(r.score), 4),
                    "tool_wear": float(r.tool_wear),
                    "torque": float(r.torque),
                    "rotational_speed": float(r.rotational_speed),
                }
                for r in fn.sort_values("score").itertuples()
            ],
            "max_score": float(fn["score"].max()) if len(fn) else None,
        },
        "false_positives": {
            "count": int(len(fp)),
            "by_product_type": {k: int(v) for k, v in fp["product_type"].value_counts().items()},
            "share_near_a_failure_mechanism": float(near_any.mean()) if len(fp) else None,
            "score_quantiles": {
                q: float(fp["score"].quantile(float(q))) for q in ("0.25", "0.5", "0.75")
            }
            if len(fp)
            else {},
        },
        "true_positives_median_score": float(tp["score"].median()) if len(tp) else None,
    }


def run(report_path: Path = REPORT_PATH, figures_dir: Path | None = FIGURES_DIR) -> dict[str, Any]:
    """Execute the study and write its JSON report (and figures)."""
    params = load_params()
    seed = params.seed
    train = pd.read_csv(PROCESSED_DIR / "train.csv")
    validation = pd.read_csv(PROCESSED_DIR / "validation.csv")
    raw = pd.read_csv(RAW_CSV)
    raw = raw[raw["UDI"].isin(validation["udi"])]  # validation rows only
    x_tr, y_tr = split_features_target(train, TARGET)
    x_val, y_val = split_features_target(validation, TARGET)
    threshold = 0.5
    rf_params = params.model.model_dump(exclude={"config_name", "architecture"})

    models: dict[str, Any] = {
        "Dummy (most_frequent)": DummyClassifier(strategy="most_frequent").fit(x_tr, y_tr),
        "Dummy (stratified)": DummyClassifier(strategy="stratified", random_state=seed).fit(
            x_tr, y_tr
        ),
        "LogisticRegression+physics": build_pipeline(
            "LogisticRegression", {"alpha": 1.0, "random_state": seed}, True, y_tr
        ).fit(x_tr, y_tr),
        "RandomForest C1+physics (artifact)": joblib.load(MODELS_DIR / MODEL_FILE),
        "XGBoost+physics": build_pipeline("XGBClassifier", XGB_PARAMS, True, y_tr).fit(x_tr, y_tr),
        "RandomForest C1+physics+sigmoid calibration": CalibratedClassifierCV(
            build_pipeline("RandomForestClassifier", rf_params, True, y_tr),
            method="sigmoid",
            cv=StratifiedKFold(5, shuffle=True, random_state=seed),
        ).fit(x_tr, y_tr),
    }
    scores = {name: m.predict_proba(x_val)[:, 1] for name, m in models.items()}
    rf, xgb = "RandomForest C1+physics (artifact)", "XGBoost+physics"

    results = {name: classification_metrics(y_val, s, threshold) for name, s in scores.items()}
    for name, m in results.items():
        LOGGER.info(
            "%-45s f1_macro=%.3f recall=%.3f AP=%.3f brier=%.4f",
            name,
            m["f1_macro"],
            m["recall_failure"],
            m["average_precision"],
            m["brier_score"],
        )

    oof = {
        "RandomForest C1+physics": oof_threshold(
            lambda: build_pipeline("RandomForestClassifier", rf_params, True, y_tr),
            x_tr,
            y_tr,
            seed,
        ),
        "XGBoost+physics": oof_threshold(
            lambda: build_pipeline("XGBClassifier", XGB_PARAMS, True, y_tr), x_tr, y_tr, seed
        ),
    }
    for name, key in (("RandomForest C1+physics", rf), ("XGBoost+physics", xgb)):
        t = oof[name]["threshold"]
        oof[name]["validation_metrics_at_oof_threshold"] = classification_metrics(
            y_val, scores[key], t
        )

    report = {
        "evaluated_on": "validation",
        "test_set_used": False,
        "decision_threshold": threshold,
        "validation_rows": int(len(y_val)),
        "validation_failures": int(y_val.sum()),
        "models": results,
        "bootstrap": {
            rf: bootstrap_intervals(y_val, scores[rf], threshold),
            xgb: bootstrap_intervals(y_val, scores[xgb], threshold),
        },
        "paired_bootstrap_rf_minus_xgb": paired_bootstrap(
            y_val, scores[rf], scores[xgb], threshold
        ),
        "threshold_sweep": {
            rf: threshold_sweep(y_val, scores[rf]),
            xgb: threshold_sweep(y_val, scores[xgb]),
        },
        "oof_threshold_on_d1": oof,
        "calibration": {
            name: calibration_summary(y_val, scores[name])
            for name in (rf, xgb, "RandomForest C1+physics+sigmoid calibration")
        },
        "error_analysis": {
            rf: error_analysis(validation, scores[rf], threshold, raw),
            xgb: error_analysis(validation, scores[xgb], threshold, raw),
        },
    }
    write_json(report_path, report)

    if figures_dir is not None:
        from ml import plots

        prevalence = float(y_val.mean())
        plots.plot_confusion(
            y_val,
            scores[rf],
            threshold,
            "RandomForest C1 + physics (validation, threshold 0.5)",
            figures_dir / "fig10_confusion_matrix_rf_c1.png",
        )
        plots.plot_roc_pr(
            {
                "RandomForest C1": (y_val, scores[rf]),
                "XGBoost": (y_val, scores[xgb]),
                "LogisticRegression": (y_val, scores["LogisticRegression+physics"]),
            },
            figures_dir / "fig11_roc_pr_curves.png",
            prevalence,
        )
        plots.plot_calibration(
            {
                "RandomForest C1": (y_val, scores[rf]),
                "XGBoost": (y_val, scores[xgb]),
                "RF C1 + sigmoid": (y_val, scores["RandomForest C1+physics+sigmoid calibration"]),
            },
            figures_dir / "fig12_calibration.png",
        )
        plots.plot_threshold_tradeoff(
            {
                "RandomForest C1 + physics": report["threshold_sweep"][rf],
                "XGBoost + physics": report["threshold_sweep"][xgb],
            },
            threshold,
            figures_dir / "fig13_threshold_tradeoff.png",
        )
        plots.plot_error_breakdown(
            report["error_analysis"][rf]["false_negatives"]["by_failure_mode"],
            "Missed failures (FN) of RandomForest C1 by failure mode",
            figures_dir / "fig14_false_negatives_by_mode.png",
        )
    return report


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    parser = argparse.ArgumentParser(description="Phase 4 evaluation study (validation only).")
    parser.add_argument("--no-figures", action="store_true")
    args = parser.parse_args()
    run(figures_dir=None if args.no_figures else FIGURES_DIR)
    return 0


if __name__ == "__main__":
    sys.exit(main())
