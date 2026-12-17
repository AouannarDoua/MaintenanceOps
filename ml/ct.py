"""Continuous Training: one candidate cycle, the promotion decision and the release.

The same commands run locally (now) and in the CT workflow (``.github/workflows/ct.yml``
once the shared MLflow server and the S3 DVC remote exist).

``python -m ml.ct run --base <git ref>``
  1. detect  - classify the files changed since ``base``: data (``*.dvc``), configuration
               (``params.yaml``, ``dvc.yaml``) or ML code (``ml/``, ``requirements-ml.txt``).
               Anything else (docs, frontend, API) does NOT retrain: the cycle stops.
  2. train   - ``dvc repro``: validate -> prepare -> train -> evaluate (validation set).
  3. gates   - the test suite with coverage, the data validation reports.
  4. bench   - resource benchmark of the candidate artifact.
  5. track   - MLflow run: params, metrics, traceability tags, artifacts.
  6. decide  - frozen ``promotion_policy.yaml`` against the champion's validation report.
  7. record  - the decision is attached to the run, accepted AND rejected.
  8. release - accepted only: register version N, alias ``candidate``, package the bundle
               (``var/releases/vN``, ``model_version = vN``), store it with the run and
               write the CT -> CD payload.

``python -m ml.ct confirm --version N --smoke-report smoke.json``
  After the deployment of version N, the smoke test report of THAT deployment moves the
  ``champion`` alias. A failed smoke test leaves the champion unchanged (rollback side).

A rejected candidate is never registered, packaged or deployed, and the test set is never
read by any step (the final test evaluation is ``ml.final_report``, run once at the end).
"""

import argparse
import json
import logging
import os
import shutil
import subprocess
import sys
from datetime import UTC, datetime
from fnmatch import fnmatch
from pathlib import Path
from typing import Any

from ml import benchmark, tracking
from ml.config import METADATA_FILE, MODELS_DIR, PROCESSED_DIR, REPO_ROOT
from ml.io_utils import read_json, write_json
from ml.metadata import git_state, sha256_file
from ml.package import package
from ml.promotion import coverage_from_xml, decide, load_policy

LOGGER = logging.getLogger(__name__)

CT_DIR = REPO_ROOT / "var" / "ct"
RELEASES_DIR = REPO_ROOT / "var" / "releases"
EVALUATION_PATH = REPO_ROOT / "reports" / "metrics" / "validation.json"
VALIDATION_REPORTS = tuple(
    REPO_ROOT / "reports" / "validation" / name
    for name in ("train.json", "train_isolation.json", "validation.json")
)
FIGURES = tuple(
    REPO_ROOT / "reports" / "figures" / name
    for name in ("eval_confusion_matrix.png", "eval_roc_pr.png", "eval_calibration.png")
)

# Which changed paths retrain a model. Order matters only for the report.
TRIGGERS: dict[str, tuple[str, ...]] = {
    "data": ("data/*.dvc", "data/*/*.dvc", "data/*/manifest.json"),
    "config": ("params.yaml", "dvc.yaml"),
    "ml_code": ("ml/*.py", "ml/*/*.py", "requirements-ml.txt"),
}
# Reported, never a retraining trigger: a policy change needs a new policy_version.
POLICY_FILES = ("promotion_policy.yaml",)
BENCH = {"rounds": 3, "calls": 300, "train_reps": 3, "cold_starts": 3}


# ---------------------------------------------------------------------------- detection


def classify_changes(paths: list[str]) -> dict[str, Any]:
    """Group changed paths by trigger; ``retrain`` is true for data/config/ML code."""
    groups: dict[str, list[str]] = {name: [] for name in (*TRIGGERS, "policy", "other")}
    for path in sorted(set(paths)):
        path = path.replace("\\", "/")
        kind = next(
            (n for n, globs in TRIGGERS.items() if any(fnmatch(path, g) for g in globs)),
            "policy" if path in POLICY_FILES else "other",
        )
        groups[kind].append(path)
    triggers = [name for name in TRIGGERS if groups[name]]
    return {"retrain": bool(triggers), "triggers": triggers, "changed": groups}


def git(*args: str, repo_root: Path = REPO_ROOT) -> str:
    return subprocess.run(
        ["git", *args], cwd=repo_root, capture_output=True, text=True, check=True
    ).stdout.strip()


def detect_changes(base: str, head: str = "HEAD", repo_root: Path = REPO_ROOT) -> dict:
    """Changes between two commits (what a push to ``main`` brings)."""
    paths = git("diff", "--name-only", base, head, repo_root=repo_root).splitlines()
    return {
        "base": git("rev-parse", base, repo_root=repo_root),
        "head": git("rev-parse", head, repo_root=repo_root),
        **classify_changes(paths),
    }


# ------------------------------------------------------------------------------- steps


def _python_env() -> dict[str, str]:
    """Environment in which ``python`` (used by dvc.yaml stages) is this interpreter."""
    env = dict(os.environ)
    env["PATH"] = str(Path(sys.executable).parent) + os.pathsep + env.get("PATH", "")
    return env


def reproduce(repo_root: Path = REPO_ROOT) -> None:
    """``dvc repro``: only the stages whose inputs changed are executed."""
    subprocess.run(
        [sys.executable, "-m", "dvc", "repro"], cwd=repo_root, env=_python_env(), check=True
    )


def run_tests(out_dir: Path, repo_root: Path = REPO_ROOT) -> tuple[bool, float | None]:
    """Run the test suite with coverage; return (passed, line coverage)."""
    xml = out_dir / "coverage.xml"
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "-p",
            "no:cacheprovider",
            "--cov",
            f"--cov-report=xml:{xml}",
        ],
        cwd=repo_root,
        env=_python_env(),
        capture_output=True,
        text=True,
        check=False,
    )
    (out_dir / "pytest.txt").write_text(result.stdout[-20000:], encoding="utf-8")
    return result.returncode == 0, coverage_from_xml(xml) if xml.exists() else None


def _display(path: Path) -> str:
    """Repository-relative path when possible (no machine path in reports)."""
    return (path.relative_to(REPO_ROOT) if path.is_relative_to(REPO_ROOT) else path).as_posix()


def release(run_id: str, version: str, git_sha: str, releases_dir: Path | None = None) -> dict:
    """Package an accepted, registered version and return the CT -> CD payload."""
    bundle = (releases_dir or RELEASES_DIR) / tracking.version_label(version)
    if bundle.exists():
        shutil.rmtree(bundle)
    manifest = package(
        model_dir=MODELS_DIR,
        metrics_dir=EVALUATION_PATH.parent,
        train_csv=PROCESSED_DIR / "train.csv",
        output_dir=bundle,
        registered_version=version,
        mlflow_run_id=run_id,
    )
    tracking.log_bundle(run_id, bundle)
    return {
        "model_version": tracking.version_label(version),
        "registered_model": tracking.REGISTERED_MODEL,
        "registry_version": version,
        "mlflow_run_id": run_id,
        "bundle_local_path": _display(bundle),
        "bundle_mlflow_uri": f"runs:/{run_id}/bundle",
        "bundle_manifest_sha256": sha256_file(bundle / "manifest.json"),
        "artifact_sha256": manifest["artifact_sha256"],
        "git_sha": git_sha,
    }


def run_cycle(
    base: str | None,
    *,
    force: bool = False,
    with_tests: bool = True,
    allow_dirty: bool = False,
    repo_root: Path = REPO_ROOT,
    out_root: Path = CT_DIR,
) -> dict[str, Any]:
    """One CT cycle. Returns (and writes) its summary."""
    started = datetime.now(UTC)
    changes = detect_changes(base, repo_root=repo_root) if base else None
    out_dir = out_root / started.strftime("%Y%m%dT%H%M%SZ")
    out_dir.mkdir(parents=True, exist_ok=True)
    summary: dict[str, Any] = {"started_at": started.isoformat(), "changes": changes}

    def finish(status: str, **extra: Any) -> dict[str, Any]:
        summary.update(status=status, **extra)
        summary["finished_at"] = datetime.now(UTC).isoformat()
        write_json(out_dir / "summary.json", summary)
        LOGGER.info("CT cycle %s -> %s", out_dir.name, status)
        return summary

    if changes is not None and not changes["retrain"] and not force:
        return finish("skipped", reason="no data, configuration or ML code change")
    state = git_state(repo_root)
    if state["git_dirty"] and not allow_dirty:
        return finish("refused", reason="uncommitted source changes: commit first (traceability)")

    reproduce(repo_root)
    metadata = read_json(MODELS_DIR / METADATA_FILE)
    sha = metadata["artifact_sha256"]
    summary["candidate"] = {
        k: metadata.get(k)
        for k in (
            "config",
            "dataset_version",
            "params",
            "artifact_sha256",
            "git_commit",
            "dvc_hash",
        )
    }

    tests_passed, coverage = run_tests(out_dir, repo_root) if with_tests else (False, None)
    summary["gates"] = {"tests_passed": tests_passed, "coverage": coverage}
    bench = benchmark.run(
        **BENCH,
        report_path=out_dir / "benchmark.json",
        figure_path=None,
        train_csv=PROCESSED_DIR / "train.csv",
        validation_csv=PROCESSED_DIR / "validation.csv",
    )

    run_id = tracking.log_training_run(
        MODELS_DIR,
        EVALUATION_PATH,
        benchmark_path=out_dir / "benchmark.json",
        report_files=[*VALIDATION_REPORTS, *FIGURES],
        tags={
            "ct_triggers": ",".join((changes or {}).get("triggers", [])) or "manual",
            "ct_base": (changes or {}).get("base", ""),
        },
        repo_root=repo_root,
    )
    summary["mlflow_run_id"] = run_id

    champion = tracking.alias_version(tracking.CHAMPION)
    champion_eval = tracking.champion_evaluation()
    summary["champion"] = (
        None
        if champion is None
        else {
            "version": str(champion.version),
            "artifact_sha256": champion.tags.get("artifact_sha256"),
        }
    )
    decision = decide(
        load_policy(),
        read_json(EVALUATION_PATH),
        metadata,
        champion_eval,
        bench,
        [read_json(p) for p in VALIDATION_REPORTS],
        tests_passed,
        coverage,
    )
    write_json(out_dir / "decision.json", decision)
    tracking.record_decision(run_id, decision)
    summary["decision"] = {k: decision[k] for k in ("promote", "failed_checks", "policy_version")}

    if not decision["promote"]:
        return finish("rejected", reason="promotion policy not satisfied: champion unchanged")
    if champion is not None and champion.tags.get("artifact_sha256") == sha:
        return finish("unchanged", reason="candidate is byte-identical to the champion")
    version = tracking.register_version(run_id)
    tracking.set_candidate(version)
    payload = release(run_id, version, state["git_commit"] or "")
    write_json(out_dir / "ct_cd_payload.json", payload)
    return finish("accepted", release=payload)


def deploy_local(version: str, target: Path, releases_dir: Path | None = None) -> Path:
    """LOCAL stand-in for the CD deployment: copy release vN into a served directory."""
    source = (releases_dir or RELEASES_DIR) / tracking.version_label(version)
    if not (source / "manifest.json").is_file():
        raise FileNotFoundError(f"no packaged release {source}")
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(source, target)
    return target


def confirm(version: str, smoke_report_path: Path) -> dict[str, Any]:
    """Move ``champion`` to ``version`` if the smoke test of its deployment passed."""
    report = read_json(smoke_report_path)
    mv = tracking.get_client().get_model_version(tracking.REGISTERED_MODEL, version)
    expected = mv.tags.get("artifact_sha256", "")
    tracking.set_champion(version, report, expected)
    return {"champion": version, "artifact_sha256": expected}


def main(argv: list[str] | None = None) -> int:
    # MLflow prints non-ASCII characters; a redirected Windows console is cp1252.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    parser = argparse.ArgumentParser(description="Continuous Training.")
    sub = parser.add_subparsers(dest="command", required=True)
    detect = sub.add_parser("detect", help="classify the changes between two commits")
    detect.add_argument("--base", required=True)
    detect.add_argument("--head", default="HEAD")
    run = sub.add_parser("run", help="one CT cycle")
    run.add_argument("--base", help="git ref of the previous state (omit: no detection)")
    run.add_argument("--force", action="store_true", help="retrain even without a trigger")
    run.add_argument("--skip-tests", action="store_true", help="tests gate then FAILS")
    run.add_argument("--allow-dirty", action="store_true")
    dep = sub.add_parser("deploy-local", help="copy release vN to a served directory")
    dep.add_argument("--version", required=True)
    dep.add_argument("--target", type=Path, required=True)
    conf = sub.add_parser("confirm", help="move champion after a passing smoke test")
    conf.add_argument("--version", required=True)
    conf.add_argument("--smoke-report", type=Path, required=True)
    args = parser.parse_args(argv)

    if args.command == "detect":
        result: Any = detect_changes(args.base, args.head)
    elif args.command == "run":
        result = run_cycle(
            args.base,
            force=args.force,
            with_tests=not args.skip_tests,
            allow_dirty=args.allow_dirty,
        )
    elif args.command == "deploy-local":
        result = {"deployed": str(deploy_local(args.version, args.target))}
    else:
        result = confirm(args.version, args.smoke_report)
    print(json.dumps(result, indent=2))
    return 0 if not isinstance(result, dict) or result.get("status") != "refused" else 1


if __name__ == "__main__":
    sys.exit(main())
