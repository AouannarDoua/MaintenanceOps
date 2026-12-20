"""Build the ``metadata.json`` that travels with every model artifact.

The metadata is the single source for the Model Card served by the API: it describes the
artifact actually loaded, never "the latest MLflow version". Fields that only exist later
in the lifecycle are present from the start with ``null`` and filled by the stage that
owns them:

* ``dvc_hash``        - phase 7 (DVC), hash of the training data version;
* ``mlflow_run_id``   - phase 8 (MLflow tracking);
* ``metrics``         - evaluate stage (validation set);
* ``model_version``   - promotion (phase 10), only for an accepted candidate.
"""

import hashlib
import platform
import subprocess
from datetime import UTC, datetime
from importlib import metadata as importlib_metadata
from pathlib import Path
from typing import Any

from ml.features import FEATURES, PRODUCT_TYPES, TARGET, TARGET_LABELS
from ml.preprocess import ENGINEERED_FEATURES

SCHEMA_VERSION = 1
TRACKED_LIBRARIES = ("scikit-learn", "numpy", "pandas", "joblib")


def sha256_file(path: Path) -> str:
    """SHA-256 of a file, read in chunks."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def git_state(repo_root: Path) -> dict[str, Any]:
    """Full commit SHA and whether tracked files differ from it (``None`` outside Git)."""
    try:
        commit = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=repo_root, capture_output=True, text=True, check=True
        ).stdout.strip()
        status = subprocess.run(
            ["git", "status", "--porcelain", "--untracked-files=no"],
            cwd=repo_root,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return {"git_commit": None, "git_dirty": None}
    return {"git_commit": commit, "git_dirty": bool(status)}


def library_versions(architecture: str) -> dict[str, str]:
    """Versions needed to load the artifact safely (must match the serving image)."""
    names = list(TRACKED_LIBRARIES) + (["xgboost"] if architecture == "XGBClassifier" else [])
    return {name: importlib_metadata.version(name) for name in names}


def build_metadata(
    *,
    model_path: Path,
    config_name: str,
    architecture: str,
    params: dict[str, Any],
    engineered: bool,
    dataset: dict[str, Any],
    training_duration_seconds: float,
    repo_root: Path,
    decision_threshold: float = 0.5,
) -> dict[str, Any]:
    """Assemble the training metadata of a freshly saved artifact."""
    return {
        "schema_version": SCHEMA_VERSION,
        "model_version": None,
        "architecture": architecture,
        "config": config_name,
        "params": params,
        "feature_engineering": {
            "enabled": engineered,
            "derived_features": list(ENGINEERED_FEATURES) if engineered else [],
        },
        "input_features": list(FEATURES),
        "product_types": list(PRODUCT_TYPES),
        "target": TARGET,
        "labels": {str(k): v for k, v in TARGET_LABELS.items()},
        "decision_threshold": decision_threshold,
        "dataset_version": dataset.get("dataset_version"),
        "train_data_sha256": dataset.get("sha256"),
        "train_rows": dataset.get("rows"),
        "train_failures": dataset.get("failures"),
        "dvc_hash": None,
        **git_state(repo_root),
        "mlflow_run_id": None,
        "metrics": None,
        "training_duration_seconds": round(training_duration_seconds, 4),
        "training_date": datetime.now(UTC).isoformat(),
        "artifact_file": model_path.name,
        "artifact_sha256": sha256_file(model_path),
        "artifact_size_bytes": model_path.stat().st_size,
        "python_version": platform.python_version(),
        "library_versions": library_versions(architecture),
    }
