"""Environment and repository-configuration tests (phase 1).

These tests guard against silent drift: wrong interpreter, installed versions that
differ from the pins (the training and serving stacks must stay identical, otherwise
a joblib artifact may not load or may predict differently), and configuration files
that would leak secrets or data into Git.
"""

import importlib
import sys
from importlib import metadata
from pathlib import Path

import pytest
import yaml

from scripts.check_env import read_pins

CRITICAL_MODULES = [
    "numpy",
    "pandas",
    "sklearn",
    "joblib",
    "xgboost",
    "fastapi",
    "pydantic",
    "pydantic_settings",
    "uvicorn",
    "prometheus_client",
    "mlflow",
    "dvc",
    "dvc_s3",
    "matplotlib",
    "seaborn",
    "psutil",
    "yaml",
    "requests",
]


def test_python_is_3_12() -> None:
    assert sys.version_info[:2] == (3, 12)


@pytest.mark.parametrize("module_name", CRITICAL_MODULES)
def test_critical_module_imports(module_name: str) -> None:
    importlib.import_module(module_name)


def test_installed_versions_match_pins() -> None:
    pins = read_pins()
    assert pins, "no pinned requirement found"
    mismatches = {
        dist: (metadata.version(dist), pinned)
        for dist, pinned in pins.items()
        if metadata.version(dist) != pinned
    }
    assert not mismatches, f"installed != pinned: {mismatches}"


def test_serving_requirements_exclude_training_tools(repo_root: Path) -> None:
    serving = set(read_pins(("requirements.txt",)))
    forbidden = {"mlflow", "dvc", "xgboost", "matplotlib", "seaborn", "pytest", "ipykernel"}
    assert not serving & forbidden


def test_every_requirement_is_pinned(repo_root: Path) -> None:
    for name in ("requirements.txt", "requirements-ml.txt", "requirements-dev.txt"):
        for line in (repo_root / name).read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith(("#", "-r")):
                continue
            assert "==" in line, f"{name}: unpinned requirement '{line}'"


def test_params_documented_configuration(repo_root: Path) -> None:
    params = yaml.safe_load((repo_root / "params.yaml").read_text(encoding="utf-8"))
    model = params["model"]
    # C1 (initial) or C2 (scenario B): they differ ONLY by max_depth.
    depth = {"C1": 5, "C2": 8, "C3": 1}[model["config_name"]]  # C3: scenario D only
    assert model == {
        "config_name": model["config_name"],
        "architecture": "RandomForestClassifier",
        "n_estimators": 100,
        "max_depth": depth,
        "random_state": 42,
        "class_weight": "balanced",
    }
    split = params["split"]
    assert split["validation_size"] == split["test_size"] == 0.15
    assert split["d1_fraction_of_pool"] == 0.70


def test_promotion_policy_is_draft_until_frozen(repo_root: Path) -> None:
    policy = yaml.safe_load((repo_root / "promotion_policy.yaml").read_text(encoding="utf-8"))
    assert policy["status"] in {"draft", "frozen"}
    assert set(policy["non_regression_tolerance"]) == {
        "f1_macro",
        "recall_failure",
        "average_precision",
    }
    if policy["status"] == "frozen":
        assert all(v is not None for v in policy["absolute_thresholds"].values())
        assert all(v is not None for v in policy["resource_limits"].values())


def test_gitignore_protects_secrets_and_data(repo_root: Path) -> None:
    gitignore = (repo_root / ".gitignore").read_text(encoding="utf-8").splitlines()
    for pattern in (".env", ".venv/", "/data/**/*.csv", "/models/*", "mlruns/", "coverage.xml"):
        assert pattern in gitignore, f"missing .gitignore pattern: {pattern}"
    assert "!.env.example" in gitignore


def test_env_example_contains_no_secret_value(repo_root: Path) -> None:
    sensitive = ("PASSWORD", "SECRET", "ACCESS_KEY", "TOKEN")
    for line in (repo_root / ".env.example").read_text(encoding="utf-8").splitlines():
        if line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        if any(word in key.upper() for word in sensitive):
            assert value.strip() == "", f"{key} must not carry a value in .env.example"
