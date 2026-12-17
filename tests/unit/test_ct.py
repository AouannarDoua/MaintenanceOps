"""Continuous Training orchestration (``ml.ct``): change detection, guards, local deploy."""

import subprocess
from pathlib import Path

import pytest

from ml import ct


@pytest.mark.parametrize(
    ("paths", "triggers"),
    [
        (["data/train/train.csv.dvc", "data/train/manifest.json"], ["data"]),
        (["params.yaml"], ["config"]),
        (["dvc.yaml", "ml/train.py"], ["config", "ml_code"]),
        (["requirements-ml.txt"], ["ml_code"]),
        (["README.md", "docs/DVC.md", "frontend/src/App.tsx", "app/main.py"], []),
        (["dvc.lock", "reports/metrics/validation.json"], []),
        (["promotion_policy.yaml"], []),
    ],
)
def test_classify_changes(paths: list[str], triggers: list[str]) -> None:
    result = ct.classify_changes(paths)
    assert result["triggers"] == triggers
    assert result["retrain"] is bool(triggers)
    assert sorted(p for group in result["changed"].values() for p in group) == sorted(paths)


def test_policy_change_is_reported_but_never_retrains() -> None:
    result = ct.classify_changes(["promotion_policy.yaml"])
    assert result["changed"]["policy"] == ["promotion_policy.yaml"]
    assert result["retrain"] is False


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
        cwd=repo,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    _git(tmp_path, "init", "-q")
    (tmp_path / "README.md").write_text("a\n", encoding="utf-8")
    (tmp_path / "params.yaml").write_text("seed: 1\n", encoding="utf-8")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-q", "-m", "init")
    return tmp_path


def test_documentation_only_change_skips_retraining(repo: Path, tmp_path: Path) -> None:
    base = _git(repo, "rev-parse", "HEAD")
    (repo / "README.md").write_text("b\n", encoding="utf-8")
    _git(repo, "commit", "-q", "-am", "docs")
    changes = ct.detect_changes(base, repo_root=repo)
    assert changes["changed"]["other"] == ["README.md"] and not changes["retrain"]
    summary = ct.run_cycle(base, repo_root=repo, out_root=tmp_path / "ct")
    assert summary["status"] == "skipped"
    assert "mlflow_run_id" not in summary and "decision" not in summary


def test_config_change_is_detected(repo: Path) -> None:
    base = _git(repo, "rev-parse", "HEAD")
    (repo / "params.yaml").write_text("seed: 2\n", encoding="utf-8")
    _git(repo, "commit", "-q", "-am", "config")
    assert ct.detect_changes(base, repo_root=repo)["triggers"] == ["config"]


def test_uncommitted_source_changes_are_refused(repo: Path, tmp_path: Path) -> None:
    (repo / "params.yaml").write_text("seed: 3\n", encoding="utf-8")  # not committed
    summary = ct.run_cycle(None, repo_root=repo, out_root=tmp_path / "ct")
    assert summary["status"] == "refused"


def test_deploy_local_copies_only_packaged_releases(tmp_path: Path) -> None:
    releases = tmp_path / "releases"
    with pytest.raises(FileNotFoundError):
        ct.deploy_local("1", tmp_path / "served", releases)
    (releases / "v1").mkdir(parents=True)
    (releases / "v1" / "manifest.json").write_text("{}", encoding="utf-8")
    target = tmp_path / "served"
    (target / "old").mkdir(parents=True)
    ct.deploy_local("1", target, releases)
    assert sorted(p.name for p in target.iterdir()) == ["manifest.json"]


# ------------------------------------------------------------------ full cycle (stubbed)


@pytest.fixture
def cycle(trained, repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict:
    """A CT cycle on the synthetic workspace, with a temporary MLflow store.

    dvc repro, pytest and the benchmark are replaced by stubs (they are exercised for real
    by the CT runs documented in docs/CONTINUOUS_TRAINING.md); the decision is forced so
    that each branch of the cycle is tested.
    """
    from ml import tracking
    from ml.evaluate import evaluate
    from ml.io_utils import read_json, write_json

    store = tmp_path / "store"
    store.mkdir()
    monkeypatch.chdir(store)
    monkeypatch.setenv("MLFLOW_TRACKING_URI", f"sqlite:///{(store / 'mlflow.db').as_posix()}")
    metrics = trained["root"] / "metrics"
    evaluate(trained["models"], trained["validation"], metrics, None, n_resamples=20)
    reports = []
    for name in ("train", "train_isolation", "validation"):
        reports.append(write_json(trained["root"] / f"{name}.json", {"passed": True}))
    processed = trained["root"] / "processed"
    processed.mkdir()
    (processed / "train.csv").write_bytes(trained["train"].read_bytes())
    sha = read_json(trained["models"] / "metadata.json")["artifact_sha256"]
    bench = {
        "artifact": {"artifact_sha256": sha},
        "inference": {"single_row_latency": {"p95_ms": 7.0}},
        "cold_start": {
            "cold_start_seconds": {"median": 2.0},
            "memory_mib_median": {"peak_during_inference": 170.0},
        },
    }

    monkeypatch.setattr(ct, "MODELS_DIR", trained["models"])
    monkeypatch.setattr(ct, "EVALUATION_PATH", metrics / "validation.json")
    monkeypatch.setattr(ct, "VALIDATION_REPORTS", tuple(reports))
    monkeypatch.setattr(ct, "FIGURES", ())
    monkeypatch.setattr(ct, "PROCESSED_DIR", processed)
    monkeypatch.setattr(ct, "RELEASES_DIR", tmp_path / "releases")
    monkeypatch.setattr(ct, "reproduce", lambda repo_root: None)
    monkeypatch.setattr(ct, "run_tests", lambda out, repo_root: (True, 0.95))
    monkeypatch.setattr(
        ct.benchmark, "run", lambda **kw: (write_json(kw["report_path"], bench), bench)[1]
    )
    verdict = {"promote": True}

    def fake_decide(*args, **kwargs):
        return {
            "promote": verdict["promote"],
            "policy_version": 1,
            "champion_present": args[3] is not None,
            "failed_checks": [] if verdict["promote"] else ["min_f1_macro"],
            "checks": [],
        }

    monkeypatch.setattr(ct, "decide", fake_decide)
    run = lambda: ct.run_cycle(None, repo_root=repo, out_root=tmp_path / "ct")  # noqa: E731
    return {"run": run, "verdict": verdict, "sha": sha, "tracking": tracking, "tmp": tmp_path}


def test_cycle_rejected_candidate_is_recorded_not_registered(cycle) -> None:
    cycle["verdict"]["promote"] = False
    summary = cycle["run"]()
    assert summary["status"] == "rejected"
    run = cycle["tracking"].get_client().get_run(summary["mlflow_run_id"])
    assert run.data.tags["promotion_status"] == "rejected"
    assert cycle["tracking"].alias_version("candidate") is None
    assert not (cycle["tmp"] / "releases").exists()


def test_cycle_accepted_then_confirmed_then_identical(cycle) -> None:
    from ml.io_utils import read_json, write_json

    summary = cycle["run"]()
    assert summary["status"] == "accepted"
    payload = summary["release"]
    assert payload["model_version"] == "v1" and payload["artifact_sha256"] == cycle["sha"]
    bundle = Path(payload["bundle_local_path"])
    assert read_json(bundle / "metadata.json")["mlflow_run_id"] == summary["mlflow_run_id"]
    assert str(cycle["tracking"].alias_version("candidate").version) == "1"
    assert cycle["tracking"].alias_version("champion") is None

    smoke = cycle["tmp"] / "smoke.json"
    write_json(
        smoke,
        {
            "ok": True,
            "checks": [
                {"name": "expected model version served", "ok": True, "detail": "served v1, x"},
                {
                    "name": "expected artifact served",
                    "ok": True,
                    "detail": f"served {cycle['sha']}, x",
                },
            ],
        },
    )
    assert ct.confirm("1", smoke)["champion"] == "1"
    assert str(cycle["tracking"].alias_version("champion").version) == "1"

    # Same artifact again: decision recorded, nothing new registered or released.
    again = cycle["run"]()
    assert again["status"] == "unchanged"
    assert again["champion"]["version"] == "1"
    assert cycle["tracking"].registry_summary()["aliases"] == {"champion": "1", "candidate": None}
