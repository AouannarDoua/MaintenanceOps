"""Promotion policy: frozen values and decision rules."""

import copy
import sys
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from ml import promotion
from ml.io_utils import read_json, write_json

SHA = "a" * 64
VAL_SHA = "v" * 64

# The frozen policy (v1, 2026-12-17). Changing promotion_policy.yaml makes this test
# fail on purpose: thresholds must never be edited to let a candidate through.
FROZEN_V1 = {
    "decision_threshold": 0.5,
    "min_test_coverage": 0.90,
    "absolute_thresholds": {"f1_macro": 0.70, "recall_failure": 0.70, "average_precision": 0.70},
    "non_regression_tolerance": {
        "f1_macro": 0.01,
        "recall_failure": 0.02,
        "average_precision": 0.025,
    },
    "resource_limits": {
        "max_artifact_size_mb": 25,
        "max_training_seconds": 300,
        "max_cold_start_seconds": 30,
        "max_inference_p95_ms": 100,
        "max_inference_peak_memory_mb": 300,
    },
}


@pytest.fixture(scope="module")
def policy() -> promotion.PromotionPolicy:
    return promotion.load_policy()


def evaluation(f1=0.77, recall=42 / 51, ap=0.81, val_sha=VAL_SHA, sha=SHA) -> dict:
    return {
        "evaluated_on": "validation",
        "decision_threshold": 0.5,
        "artifact_sha256": sha,
        "validation_set_sha256": val_sha,
        "metrics": {"f1_macro": f1, "recall_failure": recall, "average_precision": ap},
    }


def benchmark(p95=33.6, memory=169.0, size_bytes=144_494, sha=SHA) -> dict:
    return {
        "artifact": {"model_joblib_bytes": size_bytes, "artifact_sha256": sha},
        "training": {"median_seconds": 0.45},
        "cold_start": {
            "cold_start_seconds": {"median": 2.2},
            "memory_mib_median": {"peak_during_inference": memory},
        },
        "inference": {"single_row_latency": {"p95_ms": p95}},
    }


def decide(policy, candidate=None, champion=None, **overrides) -> dict:
    kwargs = {
        "candidate_eval": candidate or evaluation(),
        "candidate_metadata": {"decision_threshold": 0.5, "artifact_sha256": SHA, "config": "C"},
        "champion_eval": champion,
        "benchmark": benchmark(),
        "data_validation_reports": [{"dataset": "train", "passed": True}],
        "tests_passed": True,
        "coverage": 0.98,
    }
    kwargs.update(overrides)
    return promotion.decide(policy, **kwargs)


def test_policy_is_frozen_with_the_documented_values(policy) -> None:
    assert policy.status == "frozen"
    assert policy.policy_version == 1
    assert {"scenario_A", "scenario_B"} <= set(policy.frozen_before)
    assert policy.evaluation.decision_threshold == FROZEN_V1["decision_threshold"]
    assert policy.gates.min_test_coverage == FROZEN_V1["min_test_coverage"]
    assert policy.absolute_thresholds.model_dump() == FROZEN_V1["absolute_thresholds"]
    assert policy.non_regression_tolerance.model_dump() == FROZEN_V1["non_regression_tolerance"]
    assert policy.resource_limits.model_dump() == FROZEN_V1["resource_limits"]


def test_draft_or_malformed_policy_is_refused(tmp_path: Path, repo_root: Path) -> None:
    raw = yaml.safe_load((repo_root / "promotion_policy.yaml").read_text(encoding="utf-8"))
    draft = tmp_path / "draft.yaml"
    draft.write_text(yaml.safe_dump({**raw, "status": "draft"}), encoding="utf-8")
    with pytest.raises(ValueError, match="not frozen"):
        promotion.load_policy(draft)
    assert promotion.load_policy(draft, require_frozen=False).status == "draft"
    extra = tmp_path / "extra.yaml"
    extra.write_text(yaml.safe_dump({**raw, "bonus_points": 1}), encoding="utf-8")
    with pytest.raises(ValidationError):
        promotion.load_policy(extra)


def test_first_model_is_judged_on_floors_and_gates(policy) -> None:
    result = decide(policy)
    assert result["promote"] is True
    assert result["failed_checks"] == []
    assert result["champion_present"] is False


def test_equal_candidate_is_promoted(policy) -> None:
    assert decide(policy, champion=evaluation())["promote"] is True


@pytest.mark.parametrize(
    ("candidate_tp", "promoted"),
    [(42, True), (41, True), (40, False)],  # champion 42/51: one extra FN tolerated, not two
)
def test_recall_tolerance_is_exactly_one_missed_failure(policy, candidate_tp, promoted) -> None:
    result = decide(policy, evaluation(recall=candidate_tp / 51), champion=evaluation())
    assert result["promote"] is promoted
    assert ("non_regression_recall_failure" in result["failed_checks"]) is not promoted


@pytest.mark.parametrize(
    ("metric", "delta", "promoted"),
    [("f1", -0.0099, True), ("f1", -0.011, False), ("ap", -0.024, True), ("ap", -0.026, False)],
)
def test_f1_and_ap_tolerances(policy, metric, delta, promoted) -> None:
    candidate = evaluation(**{metric: (0.77 if metric == "f1" else 0.81) + delta})
    assert decide(policy, candidate, champion=evaluation())["promote"] is promoted


def test_improvement_on_one_metric_does_not_excuse_a_regression(policy) -> None:
    result = decide(policy, evaluation(f1=0.95, ap=0.95, recall=39 / 51), champion=evaluation())
    assert result["failed_checks"] == ["non_regression_recall_failure"]


@pytest.mark.parametrize(
    ("kwargs", "failed"),
    [
        ({"f1": 0.69}, "min_f1_macro"),
        ({"recall": 0.68}, "min_recall_failure"),
        ({"ap": 0.60}, "min_average_precision"),
    ],
)
def test_absolute_floors(policy, kwargs, failed) -> None:
    result = decide(policy, evaluation(**kwargs))
    assert result["promote"] is False
    assert failed in result["failed_checks"]


def test_different_validation_set_is_not_comparable(policy) -> None:
    result = decide(policy, evaluation(val_sha="x" * 64), champion=evaluation())
    assert result["failed_checks"] == ["same_validation_set_as_champion"]


def test_decision_threshold_must_match_the_policy(policy) -> None:
    candidate = evaluation()
    candidate["decision_threshold"] = 0.7
    meta = {"decision_threshold": 0.7, "artifact_sha256": SHA}
    result = decide(policy, candidate, candidate_metadata=meta)
    assert set(result["failed_checks"]) == {
        "decision_threshold_candidate_metadata",
        "decision_threshold_candidate_evaluation",
    }


def test_test_set_evaluation_is_rejected(policy) -> None:
    candidate = evaluation()
    candidate["evaluated_on"] = "test"
    assert decide(policy, candidate)["failed_checks"] == ["evaluated_on_validation"]


@pytest.mark.parametrize(
    ("overrides", "failed"),
    [
        (
            {"data_validation_reports": [{"dataset": "train", "passed": False}]},
            "data_validation_passed",
        ),
        ({"data_validation_reports": []}, "data_validation_passed"),
        ({"tests_passed": False}, "tests_passed"),
        ({"coverage": 0.85}, "test_coverage"),
        ({"coverage": None}, "test_coverage"),
        ({"benchmark": benchmark(p95=150.0)}, "max_inference_p95_ms"),
        ({"benchmark": benchmark(memory=400.0)}, "max_inference_peak_memory_mb"),
        ({"benchmark": benchmark(size_bytes=30_000_000)}, "max_artifact_size_mb"),
        ({"benchmark": benchmark(sha="b" * 64)}, "benchmark_matches_artifact"),
        ({"candidate_eval": evaluation(sha="b" * 64)}, "evaluation_matches_artifact"),
    ],
)
def test_gates_and_resource_limits(policy, overrides, failed) -> None:
    result = decide(policy, **overrides)
    assert result["promote"] is False
    assert result["failed_checks"] == [failed]


def test_resource_measurement_for_the_benchmark_keys(policy) -> None:
    resource = benchmark()
    resource["training"]["median_seconds"] = 301
    resource["cold_start"]["cold_start_seconds"]["median"] = 31
    result = decide(policy, benchmark=resource)
    assert result["failed_checks"] == ["max_training_seconds", "max_cold_start_seconds"]


def test_coverage_from_xml(tmp_path: Path) -> None:
    xml = tmp_path / "coverage.xml"
    xml.write_text('<?xml version="1.0" ?><coverage line-rate="0.9123"></coverage>', "utf-8")
    assert promotion.coverage_from_xml(xml) == pytest.approx(0.9123)


def test_cli_writes_decision_and_exits_zero_on_rejection(tmp_path: Path, monkeypatch) -> None:
    write_json(tmp_path / "cand.json", evaluation(recall=0.5))
    write_json(tmp_path / "champ.json", evaluation())
    write_json(tmp_path / "meta.json", {"decision_threshold": 0.5, "artifact_sha256": SHA})
    write_json(tmp_path / "bench.json", benchmark())
    write_json(tmp_path / "train.json", {"dataset": "train", "passed": True})
    (tmp_path / "cov.xml").write_text('<coverage line-rate="0.95"></coverage>', "utf-8")
    argv = [
        "promotion",
        "--candidate-eval", str(tmp_path / "cand.json"),
        "--candidate-metadata", str(tmp_path / "meta.json"),
        "--champion-eval", str(tmp_path / "champ.json"),
        "--benchmark", str(tmp_path / "bench.json"),
        "--data-validation", str(tmp_path / "train.json"),
        "--tests-passed",
        "--coverage-xml", str(tmp_path / "cov.xml"),
        "--output", str(tmp_path / "decision.json"),
    ]  # fmt: skip
    monkeypatch.setattr(sys, "argv", argv)
    assert promotion.main() == 0
    decision = read_json(tmp_path / "decision.json")
    assert decision["promote"] is False
    assert "min_recall_failure" in decision["failed_checks"]
    assert "non_regression_recall_failure" in decision["failed_checks"]


def test_decide_does_not_mutate_inputs(policy) -> None:
    candidate, champion = evaluation(), evaluation()
    before = copy.deepcopy((candidate, champion))
    decide(policy, candidate, champion=champion)
    assert (candidate, champion) == before
