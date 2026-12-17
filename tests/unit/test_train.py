"""Training stage and metadata generation tests (small synthetic data, temporary dirs)."""

from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import pytest
import yaml

from ml import compare_models, train
from ml.features import FEATURES, TARGET
from ml.io_utils import read_json, write_json
from ml.metadata import build_metadata, git_state, sha256_file
from ml.prepare_data import clean_raw, write_csv
from ml.preprocess import split_features_target
from tests.conftest import make_raw_frame

REQUIRED_METADATA = {
    "model_version",
    "architecture",
    "config",
    "params",
    "dataset_version",
    "dvc_hash",
    "git_commit",
    "mlflow_run_id",
    "metrics",
    "training_duration_seconds",
    "training_date",
    "artifact_sha256",
    "input_features",
    "library_versions",
}


@pytest.fixture
def workspace(tmp_path: Path, repo_root: Path) -> dict[str, Path]:
    frame = clean_raw(make_raw_frame(n_rows=800, seed=11))
    write_csv(frame.iloc[:600], tmp_path / "train.csv")
    write_csv(frame.iloc[600:], tmp_path / "validation.csv")
    write_json(tmp_path / "manifest.json", {"dataset_version": "D1", "sha256": "abc", "rows": 600})
    params = yaml.safe_load((repo_root / "params.yaml").read_text(encoding="utf-8"))
    params["model"]["n_estimators"] = 15
    (tmp_path / "params.yaml").write_text(yaml.safe_dump(params), encoding="utf-8")
    return {"root": tmp_path, "train": tmp_path / "train.csv", "params": tmp_path / "params.yaml"}


def run_train(ws: dict[str, Path], output: str = "models") -> dict:
    return train.train(
        train_csv=ws["train"],
        manifest_path=ws["root"] / "manifest.json",
        output_dir=ws["root"] / output,
        params_path=ws["params"],
        repo_root=ws["root"],
    )


def test_train_writes_artifact_and_metadata(workspace) -> None:
    meta = run_train(workspace)
    model_dir = workspace["root"] / "models"
    assert (model_dir / "model.joblib").exists()
    assert read_json(model_dir / "metadata.json") == meta
    assert set(meta) >= REQUIRED_METADATA
    assert meta["artifact_sha256"] == sha256_file(model_dir / "model.joblib")
    assert meta["dataset_version"] == "D1"
    assert meta["config"] == "C1"
    assert meta["params"]["max_depth"] == 5
    assert meta["model_version"] is None  # assigned only at promotion
    assert meta["input_features"] == list(FEATURES)
    assert meta["feature_engineering"]["enabled"] is True
    assert meta["training_duration_seconds"] > 0


def test_saved_artifact_is_a_full_pipeline_on_raw_features(workspace) -> None:
    run_train(workspace)
    model = joblib.load(workspace["root"] / "models" / "model.joblib")
    assert [name for name, _ in model.steps] == ["features", "preprocess", "model"]
    x, _ = split_features_target(pd.read_csv(workspace["root"] / "validation.csv"), TARGET)
    proba = model.predict_proba(x)[:, 1]
    assert ((proba >= 0) & (proba <= 1)).all()


def test_retraining_gives_identical_predictions(workspace) -> None:
    run_train(workspace, "a")
    run_train(workspace, "b")
    x, _ = split_features_target(pd.read_csv(workspace["root"] / "validation.csv"), TARGET)
    a = joblib.load(workspace["root"] / "a" / "model.joblib")
    b = joblib.load(workspace["root"] / "b" / "model.joblib")
    np.testing.assert_array_equal(a.predict_proba(x), b.predict_proba(x))


def test_train_rejects_invalid_training_data(workspace) -> None:
    pd.read_csv(workspace["train"]).assign(product_type="Z").to_csv(workspace["train"], index=False)
    with pytest.raises(ValueError, match="failed validation"):
        run_train(workspace)


def test_git_state_outside_a_repository(tmp_path: Path) -> None:
    assert git_state(tmp_path) == {"git_commit": None, "git_dirty": None}


def test_git_state_in_this_repository(repo_root: Path) -> None:
    state = git_state(repo_root)
    assert state["git_commit"] is None or len(state["git_commit"]) == 40


def test_metadata_tracks_xgboost_version_only_when_needed(tmp_path: Path) -> None:
    artifact = tmp_path / "m.joblib"
    artifact.write_bytes(b"x")
    common = {
        "model_path": artifact,
        "config_name": "X",
        "params": {},
        "engineered": False,
        "dataset": {},
        "training_duration_seconds": 1.0,
        "repo_root": tmp_path,
    }
    rf = build_metadata(architecture="RandomForestClassifier", **common)
    xgb = build_metadata(architecture="XGBClassifier", **common)
    assert "xgboost" not in rf["library_versions"]
    assert "xgboost" in xgb["library_versions"]
    assert rf["feature_engineering"]["derived_features"] == []


def test_compare_models_never_uses_test_set(workspace, monkeypatch) -> None:
    """The study only receives train and validation paths and records it."""
    monkeypatch.setattr(compare_models, "CV_FOLDS", 2)
    monkeypatch.setattr(
        compare_models, "load_params", lambda: train.load_params(workspace["params"])
    )
    results = compare_models.run(
        workspace["train"], workspace["root"] / "validation.csv", workspace["root"] / "reports"
    )
    report = read_json(workspace["root"] / "reports" / "model_comparison.json")
    assert report["test_set_used"] is False
    assert len(results) == 6
    assert {r["name"] for r in results} >= {"RandomForestClassifier", "XGBClassifier+physics"}
    assert (workspace["root"] / "reports" / "model_comparison.md").read_text(
        encoding="utf-8"
    ).count("\n") == 8
