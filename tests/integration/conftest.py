"""API test fixtures.

A small but REAL bundle is built once per session from synthetic data (train 15 trees,
evaluate, package) so the API tests run in CI without the dataset or the real model.
"""

import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from ml.evaluate import evaluate
from ml.package import package
from tests.conftest import REPO_ROOT, make_workspace, run_train

VALID_INPUT = {
    "product_type": "M",
    "air_temperature": 300.0,
    "process_temperature": 310.0,
    "rotational_speed": 1500,
    "torque": 40.0,
    "tool_wear": 100,
}


@pytest.fixture(scope="session")
def bundle_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    workspace = make_workspace(tmp_path_factory.mktemp("api_workspace"))
    run_train(workspace)
    metrics = workspace["root"] / "metrics"
    evaluate(workspace["root"] / "models", workspace["validation"], metrics, None, 30)
    out = workspace["root"] / "bundle"
    package(
        workspace["root"] / "models",
        metrics,
        workspace["train"],
        REPO_ROOT / "promotion_policy.yaml",
        out,
    )
    return out


def make_settings(model_dir: Path, **overrides) -> Settings:
    values = {"model_dir": model_dir, "database_url": "sqlite://", "app_env": "test"}
    return Settings(_env_file=None, **{**values, **overrides})


@pytest.fixture
def client(bundle_dir: Path) -> Iterator[TestClient]:
    """API with the synthetic bundle and an empty in-memory history."""
    with TestClient(create_app(make_settings(bundle_dir))) as test_client:
        yield test_client


@pytest.fixture
def bundle_copy(bundle_dir: Path, tmp_path: Path) -> Path:
    """A private copy of the bundle that a test may damage."""
    return Path(shutil.copytree(bundle_dir, tmp_path / "bundle"))
