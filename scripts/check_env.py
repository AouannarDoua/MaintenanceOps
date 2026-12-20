"""Functional compatibility check of the MaintenanceOps Python environment.

Goes beyond ``pip check``: every critical library is imported AND exercised
(fit, serialize, reload, log, register, serve) on a tiny synthetic dataset,
so incompatibilities surface now instead of during training or deployment.

Usage (from the repository root):
    python scripts/check_env.py
    python scripts/check_env.py --report reports/environment/env_check_windows.json

The synthetic data used here is random noise for smoke-testing only; it says
nothing about model quality.

Note: no ``from __future__ import annotations`` here. FastAPI resolves string
annotations against module globals, so a Pydantic model defined inside a
function would silently become a query parameter (every call -> 422).
"""

import argparse
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
import warnings
from collections.abc import Callable
from datetime import UTC, datetime
from importlib import metadata
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
REQUIREMENT_FILES = ("requirements.txt", "requirements-ml.txt", "requirements-dev.txt")
PIN_PATTERN = re.compile(r"^\s*([A-Za-z0-9_.\-]+)(?:\[[^\]]+\])?==([^\s;#]+)")
EXPECTED_PYTHON = (3, 12)
# MLflow >= 3.x serializes sklearn models with skops, which refuses non-allow-listed
# types. Tree-based models need this one, explicitly reviewed and trusted because
# the model is produced by our own pipeline (never loaded from an untrusted source).
SKOPS_TRUSTED_TYPES = ["sklearn.tree._tree.Tree"]

os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")  # process-local, silences an info banner


def read_pins(files: tuple[str, ...] = REQUIREMENT_FILES) -> dict[str, str]:
    """Return {distribution_name: pinned_version} for every ``==`` pin found."""
    pins: dict[str, str] = {}
    for name in files:
        path = REPO_ROOT / name
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            match = PIN_PATTERN.match(line)
            if match:
                pins[match.group(1)] = match.group(2)
    return pins


def _synthetic_frame(n_rows: int = 400) -> tuple[Any, Any]:
    """Build a small frame with the project's snake_case feature names."""
    import numpy as np
    import pandas as pd

    rng = np.random.default_rng(42)
    frame = pd.DataFrame(
        {
            "product_type": rng.choice(["L", "M", "H"], size=n_rows),
            "air_temperature": rng.normal(300.0, 2.0, n_rows),
            "process_temperature": rng.normal(310.0, 1.5, n_rows),
            "rotational_speed": rng.normal(1540.0, 180.0, n_rows),
            "torque": rng.normal(40.0, 10.0, n_rows),
            "tool_wear": rng.integers(0, 250, n_rows),
        }
    )
    target = (rng.random(n_rows) < 0.1).astype(int)
    return frame, target


def _build_pipeline(classifier: Any) -> Any:
    from sklearn.compose import ColumnTransformer
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import OneHotEncoder, StandardScaler

    numeric = ["air_temperature", "process_temperature", "rotational_speed", "torque", "tool_wear"]
    preprocessor = ColumnTransformer(
        [
            ("num", StandardScaler(), numeric),
            ("cat", OneHotEncoder(categories=[["L", "M", "H"]]), ["product_type"]),
        ]
    )
    return Pipeline([("preprocess", preprocessor), ("model", classifier)])


def check_python() -> str:
    if sys.version_info[:2] != EXPECTED_PYTHON:
        raise RuntimeError(f"Python {EXPECTED_PYTHON} expected, got {platform.python_version()}")
    return platform.python_version()


def check_pins() -> str:
    pins = read_pins()
    mismatches = []
    for dist, pinned in pins.items():
        try:
            installed = metadata.version(dist)
        except metadata.PackageNotFoundError:
            mismatches.append(f"{dist}: not installed (pinned {pinned})")
            continue
        if installed != pinned:
            mismatches.append(f"{dist}: installed {installed} != pinned {pinned}")
    if mismatches:
        raise RuntimeError("; ".join(mismatches))
    return f"{len(pins)} pinned distributions match"


def check_sklearn_pipeline_joblib(workdir: Path) -> str:
    import joblib
    import numpy as np
    from sklearn.ensemble import RandomForestClassifier

    frame, target = _synthetic_frame()
    pipeline = _build_pipeline(
        RandomForestClassifier(
            n_estimators=20, max_depth=5, random_state=42, class_weight="balanced"
        )
    )
    pipeline.fit(frame, target)
    path = workdir / "model.joblib"
    joblib.dump(pipeline, path)
    reloaded = joblib.load(path)
    if not np.array_equal(pipeline.predict_proba(frame), reloaded.predict_proba(frame)):
        raise RuntimeError("predict_proba differs after joblib round-trip")
    return f"RandomForest pipeline fit + joblib round-trip OK ({path.stat().st_size} bytes)"


def check_xgboost() -> str:
    from xgboost import XGBClassifier

    frame, target = _synthetic_frame()
    pipeline = _build_pipeline(
        XGBClassifier(
            n_estimators=20, max_depth=3, random_state=42, n_jobs=1, eval_metric="logloss"
        )
    )
    pipeline.fit(frame, target)
    proba = pipeline.predict_proba(frame.head(5))
    if proba.shape != (5, 2):
        raise RuntimeError(f"unexpected predict_proba shape {proba.shape}")
    return "XGBoost inside sklearn Pipeline fit + predict_proba OK"


def check_mlflow_registry(workdir: Path) -> str:
    """Log a run, register a model and set/read an alias on a sqlite backend."""
    import mlflow
    from mlflow import MlflowClient
    from sklearn.ensemble import RandomForestClassifier

    db_uri = f"sqlite:///{(workdir / 'mlflow.db').as_posix()}"
    mlflow.set_tracking_uri(db_uri)
    mlflow.set_registry_uri(db_uri)
    client = MlflowClient()
    experiment_id = client.create_experiment(
        "env-check", artifact_location=(workdir / "artifacts").resolve().as_uri()
    )
    frame, target = _synthetic_frame()
    pipeline = _build_pipeline(RandomForestClassifier(n_estimators=10, random_state=42))
    pipeline.fit(frame, target)
    with mlflow.start_run(experiment_id=experiment_id) as run:
        mlflow.log_param("max_depth", 5)
        mlflow.log_metric("f1_macro", 0.5)
        mlflow.sklearn.log_model(
            pipeline,
            name="model",
            input_example=frame.head(2),
            skops_trusted_types=SKOPS_TRUSTED_TYPES,
        )
    model_name = "env-check-model"
    version = mlflow.register_model(f"runs:/{run.info.run_id}/model", model_name)
    client.set_registered_model_alias(model_name, "champion", version.version)
    resolved = client.get_model_version_by_alias(model_name, "champion")
    if resolved.version != version.version:
        raise RuntimeError("alias does not resolve to the registered version")
    loaded = mlflow.sklearn.load_model(f"models:/{model_name}@champion")
    loaded.predict_proba(frame.head(2))
    return f"tracking + registry + alias OK (run {run.info.run_id}, version {version.version})"


def check_dvc() -> str:
    result = subprocess.run(
        [sys.executable, "-m", "dvc", "--version"], capture_output=True, text=True, check=True
    )
    import dvc_s3  # noqa: F401  (S3 remote plugin must be importable)

    return f"dvc {result.stdout.strip()} + dvc-s3 plugin importable"


def check_fastapi_prometheus() -> str:
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from prometheus_client import CollectorRegistry, Counter, generate_latest
    from pydantic import BaseModel, Field

    registry = CollectorRegistry()
    counter = Counter("env_check_requests_total", "Env check requests", registry=registry)

    class Payload(BaseModel):
        torque: float = Field(ge=0)

    app = FastAPI()

    @app.post("/echo")
    def echo(payload: Payload) -> dict[str, float]:
        counter.inc()
        return {"torque": payload.torque}

    with TestClient(app) as client:
        ok = client.post("/echo", json={"torque": 40.0})
        invalid = client.post("/echo", json={"torque": -1})
    if ok.status_code != 200 or invalid.status_code != 422:
        raise RuntimeError(f"unexpected status codes {ok.status_code}/{invalid.status_code}")
    if b"env_check_requests_total 1.0" not in generate_latest(registry):
        raise RuntimeError("prometheus counter not exposed")
    return "FastAPI + Pydantic validation (200/422) + prometheus_client OK"


def check_plotting(workdir: Path) -> str:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import seaborn as sns

    frame, _ = _synthetic_frame(50)
    ax = sns.histplot(data=frame, x="torque")
    path = workdir / "plot.png"
    ax.figure.savefig(path)
    plt.close("all")
    return f"matplotlib (Agg) + seaborn render OK ({path.stat().st_size} bytes)"


def run_checks() -> dict[str, Any]:
    workdir = Path(tempfile.mkdtemp(prefix="maintenanceops-envcheck-"))
    checks: list[tuple[str, Callable[[], str]]] = [
        ("python_version", check_python),
        ("pinned_versions", check_pins),
        ("sklearn_pipeline_joblib", lambda: check_sklearn_pipeline_joblib(workdir)),
        ("xgboost", check_xgboost),
        ("mlflow_tracking_registry", lambda: check_mlflow_registry(workdir)),
        ("dvc", check_dvc),
        ("fastapi_pydantic_prometheus", check_fastapi_prometheus),
        ("matplotlib_seaborn", lambda: check_plotting(workdir)),
    ]
    results = []
    try:
        for name, func in checks:
            start = time.perf_counter()
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always")
                try:
                    detail, status = func(), "passed"
                except Exception as exc:  # report every failure, never stop early
                    detail = f"{type(exc).__name__}: {exc}"
                    status = "failed"
                    traceback.print_exc()
            results.append(
                {
                    "check": name,
                    "status": status,
                    "detail": detail,
                    "duration_seconds": round(time.perf_counter() - start, 3),
                    "warnings": sorted(
                        {f"{w.category.__name__}: {w.message}"[:200] for w in caught}
                    ),
                }
            )
            print(f"[{status.upper():6}] {name}: {detail}")
    finally:
        shutil.rmtree(workdir, ignore_errors=True)

    key_packages = [
        "numpy",
        "pandas",
        "scikit-learn",
        "xgboost",
        "mlflow",
        "dvc",
        "fastapi",
        "pydantic",
        "uvicorn",
        "prometheus-client",
        "joblib",
    ]
    return {
        "generated_at": datetime.now(UTC).isoformat(),
        "platform": platform.platform(),
        "machine": platform.machine(),
        "python": platform.python_version(),
        "packages": {p: metadata.version(p) for p in key_packages},
        "all_passed": all(r["status"] == "passed" for r in results),
        "checks": results,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--report", type=Path, help="Optional path of the JSON report to write.")
    args = parser.parse_args()

    report = run_checks()
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        with args.report.open("w", encoding="utf-8", newline="\n") as handle:  # LF on every OS
            json.dump(report, handle, indent=2)
            handle.write("\n")
        print(f"Report written to {args.report}")
    print("ALL CHECKS PASSED" if report["all_passed"] else "SOME CHECKS FAILED")
    return 0 if report["all_passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
