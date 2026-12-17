"""Model bundle assembly (``ml.package``)."""

from pathlib import Path

import pytest

from ml.evaluate import evaluate
from ml.io_utils import read_json, write_json
from ml.metadata import sha256_file
from ml.package import BUNDLE_FILES, input_profile, package, selection_summary


@pytest.fixture
def evaluated(trained) -> dict[str, Path]:
    metrics = trained["root"] / "metrics"
    evaluate(trained["models"], trained["validation"], metrics, None, n_resamples=20)
    return {**trained, "metrics": metrics}


def test_package_builds_a_verified_bundle(evaluated, repo_root: Path) -> None:
    out = evaluated["root"] / "bundle"
    manifest = package(
        evaluated["models"],
        evaluated["metrics"],
        evaluated["train"],
        repo_root / "promotion_policy.yaml",
        out,
    )
    assert set(manifest["files"]) == set(BUNDLE_FILES)
    for name, entry in manifest["files"].items():
        assert sha256_file(out / name) == entry["sha256"]
        assert (out / name).stat().st_size == entry["bytes"]
    assert sha256_file(out / "model.joblib") == sha256_file(evaluated["models"] / "model.joblib")
    assert read_json(out / "manifest.json") == manifest
    assert read_json(out / "promotion_policy.json")["status"] == "frozen"
    assert read_json(out / "selection.json") == {"test_set_used": False}


def test_package_refuses_an_evaluation_of_another_artifact(evaluated, repo_root: Path) -> None:
    report = read_json(evaluated["metrics"] / "validation.json")
    write_json(evaluated["metrics"] / "validation.json", {**report, "artifact_sha256": "0" * 64})
    with pytest.raises(ValueError, match="another artifact"):
        package(
            evaluated["models"],
            evaluated["metrics"],
            evaluated["train"],
            repo_root / "promotion_policy.yaml",
            evaluated["root"] / "b",
        )


def test_package_refuses_a_report_without_curves(evaluated, repo_root: Path) -> None:
    report = read_json(evaluated["metrics"] / "validation.json")
    report.pop("curves")
    write_json(evaluated["metrics"] / "validation.json", report)
    with pytest.raises(ValueError, match="curves"):
        package(
            evaluated["models"],
            evaluated["metrics"],
            evaluated["train"],
            repo_root / "promotion_policy.yaml",
            evaluated["root"] / "b",
        )


def test_package_refuses_a_modified_model(evaluated, repo_root: Path) -> None:
    with (evaluated["models"] / "model.joblib").open("ab") as handle:
        handle.write(b"tampered")
    with pytest.raises(ValueError, match="does not match"):
        package(
            evaluated["models"],
            evaluated["metrics"],
            evaluated["train"],
            repo_root / "promotion_policy.yaml",
            evaluated["root"] / "b",
        )


def test_input_profile_is_computed_from_training_data(workspace) -> None:
    import pandas as pd

    frame = pd.read_csv(workspace["train"])
    profile = input_profile(workspace["train"])
    assert profile["rows"] == len(frame)
    torque = profile["numeric"]["torque"]
    assert torque["min"] == frame["torque"].min() and torque["max"] == frame["torque"].max()
    assert torque["min"] <= torque["p01"] <= torque["median"] <= torque["p99"] <= torque["max"]
    assert sum(profile["product_type_share"].values()) == pytest.approx(1.0)


def test_selection_summary_keeps_only_validation_evidence() -> None:
    comparison = {
        "dataset_version": "D1",
        "train_rows": 10,
        "validation_rows": 5,
        "cv_folds": 5,
        "threshold": 0.5,
        "results": [{"name": "RF", "validation": {"f1_macro": 0.7}, "cv_d1": {}, "extra": 1}],
    }
    study = {
        "decision_threshold": 0.5,
        "models": {"RF": {"f1_macro": 0.7}},
        "paired_bootstrap_rf_minus_xgb": {},
        "oof_threshold_on_d1": {
            "RF": {"threshold": 0.7, "validation_metrics_at_oof_threshold": {}}
        },
        "error_analysis": {"RF": {"false_negatives": {"by_failure_mode": {"TWF": 2}}}},
    }
    summary = selection_summary(comparison, study)
    assert summary["test_set_used"] is False
    assert summary["comparison"]["results"] == [
        {"name": "RF", "validation": {"f1_macro": 0.7}, "cv_d1": {}}
    ]
    assert summary["study"]["oof_threshold_on_d1"] == {"RF": {"threshold": 0.7}}
    assert summary["study"]["false_negatives_by_mode"] == {"RF": {"TWF": 2}}


def test_registered_release_carries_registry_identity(evaluated, repo_root: Path) -> None:
    out = evaluated["root"] / "release"
    manifest = package(
        evaluated["models"],
        evaluated["metrics"],
        evaluated["train"],
        repo_root / "promotion_policy.yaml",
        out,
        registered_version="3",
        mlflow_run_id="abc123",
    )
    meta = read_json(out / "metadata.json")
    assert meta["model_version"] == "v3" == manifest["model_version"]
    assert meta["mlflow_run_id"] == "abc123"
    assert meta["registry"] == {
        "registered_model": "maintenanceops-failure-classifier",
        "version": "3",
    }
    # The artifact and its training metadata are unchanged.
    assert sha256_file(out / "model.joblib") == meta["artifact_sha256"]
    original = read_json(evaluated["models"] / "metadata.json")
    assert {k: meta[k] for k in original if k not in ("model_version", "mlflow_run_id")} == {
        k: v for k, v in original.items() if k not in ("model_version", "mlflow_run_id")
    }


def test_release_needs_both_version_and_run(evaluated, repo_root: Path) -> None:
    with pytest.raises(ValueError, match="both"):
        package(
            evaluated["models"],
            evaluated["metrics"],
            evaluated["train"],
            repo_root / "promotion_policy.yaml",
            evaluated["root"] / "x",
            registered_version="3",
        )
