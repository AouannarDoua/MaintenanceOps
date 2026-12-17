"""MLflow tracking and registry (``ml.tracking``) on a temporary SQLite store.

No server and no network: ``MLFLOW_TRACKING_URI`` points to a SQLite file in the test's
temporary directory, and the working directory is moved there so that run artifacts
(``./mlruns``) never land in the repository.
"""

from pathlib import Path

import pytest
import yaml

from ml import tracking
from ml.evaluate import evaluate
from ml.io_utils import read_json, write_json
from ml.metadata import sha256_file


@pytest.fixture
def store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("MLFLOW_TRACKING_URI", f"sqlite:///{(tmp_path / 'mlflow.db').as_posix()}")
    return tmp_path


@pytest.fixture
def evaluated(trained) -> dict[str, Path]:
    metrics = trained["root"] / "metrics"
    evaluate(trained["models"], trained["validation"], metrics, None, n_resamples=20)
    return {**trained, "evaluation": metrics / "validation.json"}


def _decision(promote: bool) -> dict:
    return {
        "promote": promote,
        "policy_version": 1,
        "champion_present": False,
        "failed_checks": [] if promote else ["min_recall_failure"],
        "checks": [],
    }


def _smoke(version: str, sha: str, ok: bool = True) -> dict:
    return {
        "ok": ok,
        "checks": [
            {"name": "expected model version served", "ok": ok, "detail": f"served v{version}, x"},
            {"name": "expected artifact served", "ok": ok, "detail": f"served {sha}, x"},
        ],
    }


def test_run_content_is_flat_and_traceable(evaluated, repo_root: Path) -> None:
    meta = read_json(evaluated["models"] / "metadata.json")
    evaluation = read_json(evaluated["evaluation"])
    params = tracking.run_params(meta)
    model = yaml.safe_load((repo_root / "params.yaml").read_text(encoding="utf-8"))["model"]
    assert params["config"] == model["config_name"]
    assert params["model.max_depth"] == str(model["max_depth"])
    assert all(isinstance(v, str) for v in params.values())
    metrics = tracking.run_metrics(evaluation, meta, None)
    assert metrics["val_f1_macro"] == pytest.approx(evaluation["metrics"]["f1_macro"])
    assert {"val_tp", "val_fn", "val_f1_macro_ci95_low", "artifact_size_bytes"} <= set(metrics)
    tags = tracking.trace_tags(meta, evaluation, repo_root)
    assert tags["artifact_sha256"] == meta["artifact_sha256"]
    assert tags["evaluated_on"] == "validation"
    assert len(tags["dvc_lock_md5"]) == 32 and len(tags["params_yaml_md5"]) == 32


def test_run_refuses_inconsistent_or_test_evaluations(evaluated, store: Path) -> None:
    evaluation = read_json(evaluated["evaluation"])
    for broken in ({"artifact_sha256": "0" * 64}, {"evaluated_on": "test"}):
        path = store / "broken.json"
        write_json(path, {**evaluation, **broken})
        with pytest.raises(tracking.TrackingError):
            tracking.log_training_run(evaluated["models"], path)


def test_registry_lifecycle(evaluated, store: Path) -> None:
    run_id = tracking.log_training_run(
        evaluated["models"], evaluated["evaluation"], run_name="unit"
    )
    sha = read_json(evaluated["models"] / "metadata.json")["artifact_sha256"]
    run = tracking.get_client().get_run(run_id)
    assert run.data.tags["artifact_sha256"] == sha
    assert run.data.params["dataset_version"] == "D1"
    assert run.data.metrics["val_f1_macro"] > 0

    # A rejected candidate is recorded but can never be registered.
    tracking.record_decision(run_id, _decision(False))
    assert tracking.get_client().get_run(run_id).data.tags["promotion_status"] == "rejected"
    with pytest.raises(tracking.TrackingError, match="not an accepted"):
        tracking.register_version(run_id)

    tracking.record_decision(run_id, _decision(True))
    version = tracking.register_version(run_id)
    assert version == "1"
    tracking.set_candidate(version)
    assert str(tracking.alias_version("candidate").version) == "1"
    assert tracking.alias_version("champion") is None
    assert tracking.champion_evaluation() is None

    # The champion alias only moves after a passing smoke test of this exact model.
    for report, expected in (
        (_smoke(version, sha, ok=False), sha),
        (_smoke("9", sha), sha),
        (_smoke(version, "f" * 64), sha),
        (_smoke(version, sha), "f" * 64),
    ):
        with pytest.raises(tracking.TrackingError):
            tracking.set_champion(version, report, expected)
        assert tracking.alias_version("champion") is None
    tracking.set_champion(version, _smoke(version, sha), sha)
    assert str(tracking.alias_version("champion").version) == "1"
    assert tracking.alias_version("candidate") is None

    fetched = tracking.fetch_version(store / "dl", alias="champion")
    assert sha256_file(fetched / "model.joblib") == sha
    assert tracking.champion_evaluation()["artifact_sha256"] == sha
    summary = tracking.registry_summary()
    assert summary["aliases"] == {"champion": "1", "candidate": None}
    assert summary["versions"][0]["tags"]["deployment_smoke_test"] == "passed"

    # A registry entry whose artifact was altered is refused on download.
    tracking.get_client().set_model_version_tag(
        tracking.REGISTERED_MODEL, version, "artifact_sha256", "0" * 64
    )
    with pytest.raises(tracking.TrackingError, match="mismatch"):
        tracking.fetch_version(store / "dl2", version=version)


def test_fetch_needs_exactly_one_reference(store: Path) -> None:
    with pytest.raises(ValueError):
        tracking.fetch_version(store, alias="champion", version="1")
