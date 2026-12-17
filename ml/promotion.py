"""Promotion decision: apply the frozen ``promotion_policy.yaml`` to a candidate.

The decision is a pure function of explicit inputs (policy, candidate evaluation and
metadata, champion evaluation, benchmark, data validation reports, test results), so it
is reproducible and unit-testable. A candidate is promoted only if EVERY check passes.

This module only DECIDES. Registering the model, setting the MLflow alias and deploying
are done later by the CT -> CD workflow (champion alias moved only after a successful
deployment and smoke tests).

Usage (in the CT workflow):
    python -m ml.promotion \
        --candidate-eval reports/metrics/validation.json \
        --candidate-metadata models/metadata.json \
        --champion-eval champion/validation.json \
        --benchmark reports/benchmark/benchmark_local_windows.json \
        --data-validation reports/validation/train.json reports/validation/validation.json \
        --tests-passed --coverage-xml coverage.xml
"""

import argparse
import logging
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field

from ml.config import REPO_ROOT
from ml.io_utils import read_json, write_json

LOGGER = logging.getLogger(__name__)
POLICY_PATH = REPO_ROOT / "promotion_policy.yaml"
DECISION_PATH = REPO_ROOT / "reports" / "promotion" / "decision.json"
QUALITY_METRICS = ("f1_macro", "recall_failure", "average_precision")
EPSILON = 1e-9  # float tolerance: 41/51 vs 42/51 must count as exactly one failure


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class EvaluationRule(_Strict):
    dataset: Literal["validation"]
    decision_threshold: float = Field(gt=0, lt=1)


class Gates(_Strict):
    data_validation_passed: bool
    tests_passed: bool
    min_test_coverage: float = Field(ge=0, le=1)


class QualityThresholds(_Strict):
    f1_macro: float = Field(ge=0, le=1)
    recall_failure: float = Field(ge=0, le=1)
    average_precision: float = Field(ge=0, le=1)


class ResourceLimits(_Strict):
    max_artifact_size_mb: float = Field(gt=0)
    max_training_seconds: float = Field(gt=0)
    max_cold_start_seconds: float = Field(gt=0)
    max_inference_p95_ms: float = Field(gt=0)
    max_inference_peak_memory_mb: float = Field(gt=0)


class PromotionPolicy(_Strict):
    policy_version: int = Field(ge=1)
    status: Literal["draft", "frozen"]
    frozen_on: str | None = None
    frozen_before: list[str] = []
    evaluation: EvaluationRule
    gates: Gates
    absolute_thresholds: QualityThresholds
    non_regression_tolerance: QualityThresholds
    resource_limits: ResourceLimits


def load_policy(path: Path = POLICY_PATH, require_frozen: bool = True) -> PromotionPolicy:
    """Load and validate the policy; a draft policy cannot take decisions."""
    policy = PromotionPolicy.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
    if require_frozen and policy.status != "frozen":
        raise ValueError(f"{path.name} is not frozen: no promotion decision is allowed")
    return policy


def _check(name: str, passed: bool, observed: Any, required: str) -> dict[str, Any]:
    return {"check": name, "passed": bool(passed), "observed": observed, "required": required}


def coverage_from_xml(path: Path) -> float:
    """Line coverage ratio from a Cobertura ``coverage.xml``."""
    return float(ET.parse(path).getroot().attrib["line-rate"])


def decide(
    policy: PromotionPolicy,
    candidate_eval: dict[str, Any],
    candidate_metadata: dict[str, Any],
    champion_eval: dict[str, Any] | None,
    benchmark: dict[str, Any],
    data_validation_reports: list[dict[str, Any]],
    tests_passed: bool,
    coverage: float | None,
) -> dict[str, Any]:
    """Apply every rule and return the full, explainable decision."""
    checks: list[dict[str, Any]] = []
    threshold = policy.evaluation.decision_threshold
    metrics = candidate_eval["metrics"]

    # 1. Evaluation protocol
    checks.append(
        _check(
            "evaluated_on_validation",
            candidate_eval.get("evaluated_on") == policy.evaluation.dataset,
            candidate_eval.get("evaluated_on"),
            policy.evaluation.dataset,
        )
    )
    for source, value in (
        ("candidate_metadata", candidate_metadata.get("decision_threshold")),
        ("candidate_evaluation", candidate_eval.get("decision_threshold")),
    ):
        checks.append(
            _check(f"decision_threshold_{source}", value == threshold, value, f"== {threshold}")
        )
    checks.append(
        _check(
            "evaluation_matches_artifact",
            candidate_eval.get("artifact_sha256") == candidate_metadata.get("artifact_sha256"),
            candidate_eval.get("artifact_sha256"),
            "== candidate metadata artifact_sha256",
        )
    )

    # 2. Gates: data validation and software tests
    passed_reports = [bool(r.get("passed")) for r in data_validation_reports]
    checks.append(
        _check(
            "data_validation_passed",
            bool(passed_reports) and all(passed_reports),
            {r.get("dataset", "?"): r.get("passed") for r in data_validation_reports},
            "all reports passed (at least one report)",
        )
    )
    checks.append(_check("tests_passed", tests_passed, tests_passed, "true"))
    checks.append(
        _check(
            "test_coverage",
            coverage is not None and coverage + EPSILON >= policy.gates.min_test_coverage,
            coverage,
            f">= {policy.gates.min_test_coverage}",
        )
    )

    # 3. Absolute quality thresholds
    for name in QUALITY_METRICS:
        floor = getattr(policy.absolute_thresholds, name)
        checks.append(
            _check(f"min_{name}", metrics[name] + EPSILON >= floor, metrics[name], f">= {floor}")
        )

    # 4. Non-regression against the champion (same validation set)
    if champion_eval is None:
        checks.append(
            _check("champion_exists", True, None, "no champion: first model, floors only")
        )
    else:
        same_set = candidate_eval.get("validation_set_sha256") == champion_eval.get(
            "validation_set_sha256"
        )
        checks.append(
            _check(
                "same_validation_set_as_champion",
                same_set,
                candidate_eval.get("validation_set_sha256"),
                "== champion validation_set_sha256",
            )
        )
        for name in QUALITY_METRICS:
            tolerance = getattr(policy.non_regression_tolerance, name)
            reference = champion_eval["metrics"][name]
            checks.append(
                _check(
                    f"non_regression_{name}",
                    metrics[name] + EPSILON >= reference - tolerance,
                    metrics[name],
                    f">= champion {reference:.4f} - {tolerance}",
                )
            )

    # 5. Resource budgets
    limits = policy.resource_limits
    artifact_mb = benchmark["artifact"]["model_joblib_bytes"] / 1e6
    resource_values = {
        "artifact_size_mb": (artifact_mb, limits.max_artifact_size_mb),
        "training_seconds": (benchmark["training"]["median_seconds"], limits.max_training_seconds),
        "cold_start_seconds": (
            benchmark["cold_start"]["cold_start_seconds"]["median"],
            limits.max_cold_start_seconds,
        ),
        "inference_p95_ms": (
            benchmark["inference"]["single_row_latency"]["p95_ms"],
            limits.max_inference_p95_ms,
        ),
        "inference_peak_memory_mb": (
            benchmark["cold_start"]["memory_mib_median"]["peak_during_inference"],
            limits.max_inference_peak_memory_mb,
        ),
    }
    checks.append(
        _check(
            "benchmark_matches_artifact",
            benchmark["artifact"].get("artifact_sha256")
            == candidate_metadata.get("artifact_sha256"),
            benchmark["artifact"].get("artifact_sha256"),
            "== candidate metadata artifact_sha256",
        )
    )
    for name, (value, limit) in resource_values.items():
        checks.append(_check(f"max_{name}", value <= limit, round(value, 4), f"<= {limit}"))

    failed = [c["check"] for c in checks if not c["passed"]]
    return {
        "promote": not failed,
        "policy_version": policy.policy_version,
        "candidate": {
            "config": candidate_metadata.get("config"),
            "dataset_version": candidate_metadata.get("dataset_version"),
            "artifact_sha256": candidate_metadata.get("artifact_sha256"),
        },
        "champion_present": champion_eval is not None,
        "failed_checks": failed,
        "checks": checks,
    }


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    parser = argparse.ArgumentParser(description="Apply the frozen promotion policy.")
    parser.add_argument("--policy", type=Path, default=POLICY_PATH)
    parser.add_argument("--candidate-eval", type=Path, required=True)
    parser.add_argument("--candidate-metadata", type=Path, required=True)
    parser.add_argument("--champion-eval", type=Path, help="omit when there is no champion yet")
    parser.add_argument("--benchmark", type=Path, required=True)
    parser.add_argument("--data-validation", type=Path, nargs="+", required=True)
    parser.add_argument("--tests-passed", action="store_true")
    parser.add_argument("--coverage-xml", type=Path)
    parser.add_argument("--output", type=Path, default=DECISION_PATH)
    args = parser.parse_args()

    decision = decide(
        policy=load_policy(args.policy),
        candidate_eval=read_json(args.candidate_eval),
        candidate_metadata=read_json(args.candidate_metadata),
        champion_eval=read_json(args.champion_eval) if args.champion_eval else None,
        benchmark=read_json(args.benchmark),
        data_validation_reports=[read_json(p) for p in args.data_validation],
        tests_passed=args.tests_passed,
        coverage=coverage_from_xml(args.coverage_xml) if args.coverage_xml else None,
    )
    write_json(args.output, decision)
    for check in decision["checks"]:
        LOGGER.info(
            "%s %-36s observed=%s required %s",
            "PASS" if check["passed"] else "FAIL",
            check["check"],
            check["observed"],
            check["required"],
        )
    LOGGER.info("decision: %s", "PROMOTE" if decision["promote"] else "REJECT")
    return 0  # a rejection is a valid outcome, not a workflow error


if __name__ == "__main__":
    sys.exit(main())
