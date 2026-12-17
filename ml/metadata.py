"""Build the ``metadata.json`` that travels with every model artifact.

The metadata is the single source for the Model Card served by the API: it describes the
artifact actually loaded, never "the latest MLflow version". Fields that only exist later
in the lifecycle are present from the start with ``null`` and filled by the stage that
owns them:

* ``dvc_hash``        - DVC hash (md5) of the training data file, filled by the train stage
                        when ``data/train/train.csv.dvc`` matches the file it trained on;
* ``mlflow_run_id``   - MLflow tracking (``ml.tracking``);
* ``metrics``         - evaluate stage (validation set);
* ``model_version``   - promotion (phase 10), only for an accepted candidate.
"""

import hashlib
import logging
import platform
import subprocess
from datetime import UTC, datetime
from importlib import metadata as importlib_metadata
from pathlib import Path
from typing import Any

import yaml

from ml.features import FEATURES, PRODUCT_TYPES, TARGET, TARGET_LABELS
from ml.preprocess import ENGINEERED_FEATURES

LOGGER = logging.getLogger(__name__)

SCHEMA_VERSION = 1
TRACKED_LIBRARIES = ("scikit-learn", "numpy", "pandas", "joblib")


def sha256_file(path: Path) -> str:
    """SHA-256 of a file, read in chunks."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def md5_file(path: Path) -> str:
    """MD5 of a file: the hash DVC 3 records for a single file in its ``.dvc`` pointer."""
    digest = hashlib.md5(usedforsecurity=False)
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def dvc_tracked_hash(data_path: Path) -> str | None:
    """DVC hash of ``data_path`` from its ``<name>.dvc`` pointer, if it matches the file.

    Returns ``None`` when the file is not tracked by DVC, or when its content differs from
    the pointer (data changed but ``dvc add`` not re-run): a hash that does not describe the
    data actually used must never be recorded.
    """
    pointer = data_path.with_name(data_path.name + ".dvc")
    if not (pointer.is_file() and data_path.is_file()):
        return None
    outs = (yaml.safe_load(pointer.read_text(encoding="utf-8")) or {}).get("outs") or []
    if len(outs) != 1 or outs[0].get("hash", "md5") != "md5":
        return None
    recorded = outs[0].get("md5")
    if recorded != md5_file(data_path):
        LOGGER.warning("%s differs from %s: dvc_hash not recorded", data_path, pointer.name)
        return None
    return recorded


# Git-tracked files written by `dvc repro` itself: they never make the SOURCE dirty.
PIPELINE_OUTPUTS = (":(exclude)dvc.lock", ":(exclude)reports/")


def git_state(repo_root: Path) -> dict[str, Any]:
    """Full commit SHA and whether tracked source files differ from it (``None`` outside Git).

    Pipeline outputs tracked by Git (``dvc.lock``, ``reports/``) are excluded: the
    validate stage rewrites them before ``train`` runs, on a perfectly clean commit.
    """
    try:
        commit = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=repo_root, capture_output=True, text=True, check=True
        ).stdout.strip()
        status = subprocess.run(
            ["git", "status", "--porcelain", "--untracked-files=no", "--", ".", *PIPELINE_OUTPUTS],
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
    dvc_hash: str | None = None,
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
        "dvc_hash": dvc_hash,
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
