"""Evaluation stage, evaluation-study helpers and report figures."""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from ml import evaluation_study, plots
from ml.evaluate import (
    bootstrap_intervals,
    calibration_summary,
    curve_points,
    evaluate,
    score_bands,
    threshold_sweep,
)
from ml.io_utils import read_json
from ml.preprocess import build_pipeline, split_features_target
from tests.conftest import make_raw_frame

Y = np.array([0] * 90 + [1] * 10)
SCORES = np.concatenate([np.linspace(0.0, 0.6, 90), np.linspace(0.4, 1.0, 10)])


def test_evaluate_writes_report_and_figures(trained, tmp_path: Path) -> None:
    report = evaluate(
        trained["models"], trained["validation"], tmp_path / "metrics", tmp_path / "figs", 50
    )
    on_disk = read_json(tmp_path / "metrics" / "validation.json")
    assert on_disk == report
    assert report["evaluated_on"] == "validation"
    assert report["decision_threshold"] == 0.5
    assert (
        report["artifact_sha256"]
        == read_json(trained["models"] / "metadata.json")["artifact_sha256"]
    )
    assert len(report["validation_set_sha256"]) == 64
    assert {"f1_macro", "recall_failure", "average_precision"} <= set(report["metrics"])
    assert report["curves"]["roc"][0]["fpr"] == 0.0 and report["curves"]["roc"][-1]["tpr"] == 1.0
    assert sum(band["n"] for band in report["score_bands"]) == report["metrics"]["n_samples"]
    for name in ("eval_confusion_matrix.png", "eval_roc_pr.png", "eval_calibration.png"):
        assert (tmp_path / "figs" / name).stat().st_size > 1000


def test_evaluate_without_figures(trained, tmp_path: Path) -> None:
    evaluate(trained["models"], trained["validation"], tmp_path, None, n_resamples=20)
    assert not list(tmp_path.glob("*.png"))


def test_threshold_sweep_is_monotonic_in_recall() -> None:
    rows = threshold_sweep(Y, SCORES)
    recalls = [r["recall_failure"] for r in rows]
    assert recalls == sorted(recalls, reverse=True)
    assert rows[0]["threshold"] == 0.1
    assert all(r["fn"] + round(r["recall_failure"] * 10) == 10 for r in rows)


def test_bootstrap_is_reproducible_and_brackets_the_estimate() -> None:
    first = bootstrap_intervals(Y, SCORES, 0.5, n_resamples=200, seed=1)
    second = bootstrap_intervals(Y, SCORES, 0.5, n_resamples=200, seed=1)
    assert first == second
    for interval in first.values():
        assert interval["ci95_low"] <= interval["ci95_high"]
        assert interval["std"] >= 0


def test_calibration_summary_reports_prior_baseline() -> None:
    summary = calibration_summary(Y, SCORES, n_bins=5)
    assert summary["observed_failure_rate"] == pytest.approx(0.1)
    assert summary["brier_constant_prior"] == pytest.approx(0.09)
    assert len(summary["bins"]) == 5


def test_paired_bootstrap_detects_a_better_model() -> None:
    weak = np.where(Y == 1, 0.45, 0.2)  # misses every failure at 0.5
    result = evaluation_study.paired_bootstrap(Y, SCORES, weak, 0.5, n=200)
    assert result["recall_failure"]["share_a_better"] == 1.0
    assert result["recall_failure"]["ci95_low"] > 0


def test_oof_threshold_uses_only_training_data() -> None:
    from ml.prepare_data import clean_raw

    x, y = split_features_target(clean_raw(make_raw_frame(400, seed=3)), "machine_failure")
    params = {"n_estimators": 10, "max_depth": 3, "random_state": 0, "class_weight": "balanced"}
    out = evaluation_study.oof_threshold(
        lambda: build_pipeline("RandomForestClassifier", params, True, y), x, y, seed=0
    )
    assert 0.05 <= out["threshold"] <= 0.95
    assert out["oof_f1_macro_at_best"] >= out["oof_f1_macro_at_0_5"]


def _validation_frame() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "udi": [1, 2, 3, 4],
            "product_type": ["L", "M", "H", "L"],
            "air_temperature": [300.0, 300.0, 300.0, 300.0],
            "process_temperature": [305.0, 310.0, 310.0, 310.0],
            "rotational_speed": [1300.0, 1500.0, 1500.0, 2800.0],
            "torque": [40.0, 40.0, 70.0, 5.0],
            "tool_wear": [10.0, 220.0, 200.0, 10.0],
            "machine_failure": [1, 1, 0, 0],
        }
    )


def test_mechanism_flags() -> None:
    flags = evaluation_study.mechanism_flags(_validation_frame())
    assert flags["hdf_rule"].tolist() == [True, False, False, False]
    assert flags["twf_window"].tolist() == [False, True, True, False]
    assert flags["osf_rule"].tolist() == [False, False, True, False]  # 200*70 > 13000 (H)
    assert flags["pwf_rule"].tolist()[3]  # 5 Nm * 2800 rpm ~ 1466 W < 3500 W


def test_error_analysis_counts_and_joins_failure_modes() -> None:
    validation = _validation_frame()
    raw = pd.DataFrame(
        {"UDI": [1, 2, 3, 4], "TWF": [0, 1, 0, 0], "HDF": [1, 0, 0, 0], "PWF": [0] * 4}
        | {"OSF": [0] * 4, "RNF": [0] * 4}
    )
    scores = np.array([0.9, 0.1, 0.7, 0.2])  # TP, FN (TWF), FP, TN
    result = evaluation_study.error_analysis(validation, scores, 0.5, raw)
    assert result["false_negatives"]["count"] == 1
    assert result["false_negatives"]["by_failure_mode"] == {"TWF": 1}
    assert result["false_negatives"]["rows"][0]["udi"] == 2
    assert result["false_positives"]["count"] == 1
    assert result["false_positives"]["by_product_type"] == {"H": 1}
    assert result["true_positives_median_score"] == pytest.approx(0.9)


def test_plot_helpers_write_png(tmp_path: Path) -> None:
    curves = {"A": (Y, SCORES), "B": (Y, SCORES**2)}
    paths = [
        plots.plot_roc_pr(curves, tmp_path / "roc.png", 0.1),
        plots.plot_calibration(curves, tmp_path / "cal.png", n_bins=5),
        plots.plot_threshold_tradeoff({"A": threshold_sweep(Y, SCORES)}, 0.5, tmp_path / "t.png"),
        plots.plot_error_breakdown({"TWF": 3, "PWF": 1}, "FN", tmp_path / "err.png"),
        plots.plot_latency(
            np.random.default_rng(0).gamma(4, 5, 500),
            {"p50": 18.0, "p95": 35.0, "p99": 42.0},
            tmp_path / "lat.png",
        ),
    ]
    assert all(p.stat().st_size > 1000 for p in paths)


def test_curve_points_are_real_and_thinned() -> None:
    curves = curve_points(Y, SCORES, max_points=20)
    roc, pr = curves["roc"], curves["pr"]
    assert len(roc) <= 20 and len(pr) <= 20
    assert (roc[0]["fpr"], roc[0]["tpr"]) == (0.0, 0.0)
    assert (roc[-1]["fpr"], roc[-1]["tpr"]) == (1.0, 1.0)
    assert all(a["fpr"] <= b["fpr"] for a, b in zip(roc, roc[1:], strict=False))
    assert pr[0]["recall"] == 1.0 and pr[-1]["recall"] == 0.0
    assert all(0.0 <= point["threshold"] <= 1.0 for point in roc + pr)
    untouched = curve_points(Y, SCORES, max_points=10_000)
    assert len(untouched["pr"]) > len(pr)


def test_score_bands_cover_unit_interval_and_count_failures() -> None:
    bands = score_bands(Y, SCORES, n_bands=5)
    assert bands[0]["low"] == 0.0 and bands[-1]["high"] == 1.0
    assert all(a["high"] == b["low"] for a, b in zip(bands, bands[1:], strict=False))
    assert sum(b["n"] for b in bands) == len(Y)
    assert sum(b["failures"] for b in bands) == int(Y.sum())
    assert bands[-1]["observed_failure_rate"] > bands[0]["observed_failure_rate"]


def test_score_bands_handle_ties_and_empty_bands() -> None:
    bands = score_bands(np.array([0, 1, 0, 1]), np.array([0.2, 0.2, 0.2, 0.2]), n_bands=4)
    assert sum(b["n"] for b in bands) == 4
    assert all(b["observed_failure_rate"] in (None, 0.5) for b in bands)
