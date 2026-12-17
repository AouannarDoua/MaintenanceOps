"""Train the configured model on the active training set (DVC ``train`` stage).

Inputs : ``data/processed/train.csv`` (from the ``prepare`` stage), ``params.yaml``,
         ``data/train/manifest.json`` (dataset version and hash),
         ``data/train/train.csv(.dvc)`` (DVC hash of the training data, for traceability).
Outputs: ``models/model.joblib``  - the complete sklearn Pipeline (features + preprocessing
                                    + classifier), loaded as-is by the API;
         ``models/metadata.json`` - training metadata (see ``ml.metadata``).

Only the training set is read: no validation or test data is touched here.

Usage:
    python -m ml.train
"""

import argparse
import logging
import sys
import time
from pathlib import Path
from typing import Any

import joblib
import pandas as pd

from ml.config import (
    METADATA_FILE,
    MODEL_FILE,
    MODELS_DIR,
    PARAMS_PATH,
    PROCESSED_DIR,
    REPO_ROOT,
    TRAIN_DIR,
    load_params,
)
from ml.features import TARGET
from ml.io_utils import read_json, write_json
from ml.metadata import build_metadata, dvc_tracked_hash
from ml.preprocess import build_pipeline, split_features_target
from ml.validate_data import validate_prepared

LOGGER = logging.getLogger(__name__)
JOBLIB_COMPRESSION = 3  # smaller artifact, still fast to load


def train(
    train_csv: Path = PROCESSED_DIR / "train.csv",
    manifest_path: Path = TRAIN_DIR / "manifest.json",
    output_dir: Path = MODELS_DIR,
    params_path: Path = PARAMS_PATH,
    repo_root: Path = REPO_ROOT,
    source_train_csv: Path | None = None,
) -> dict[str, Any]:
    """Validate the training data, fit the pipeline, save artifact + metadata.

    ``source_train_csv`` is the DVC-tracked training file (default: ``train.csv`` next to
    the manifest); its DVC hash is recorded in the metadata when it matches the pointer.
    """
    params = load_params(params_path)
    frame = pd.read_csv(train_csv)
    report = validate_prepared(frame, "train")
    if not report.passed:
        raise ValueError(f"training data failed validation: {[c.name for c in report.errors]}")

    x_train, y_train = split_features_target(frame, TARGET)
    model_params = params.model.model_dump(exclude={"config_name", "architecture"})
    pipeline = build_pipeline(
        params.model.architecture, model_params, params.features.engineered, y_train
    )

    start = time.perf_counter()
    pipeline.fit(x_train, y_train)
    duration = time.perf_counter() - start

    output_dir.mkdir(parents=True, exist_ok=True)
    model_path = output_dir / MODEL_FILE
    joblib.dump(pipeline, model_path, compress=JOBLIB_COMPRESSION)

    dataset = read_json(manifest_path) if manifest_path.exists() else {}
    metadata = build_metadata(
        model_path=model_path,
        config_name=params.model.config_name,
        architecture=params.model.architecture,
        params=model_params,
        engineered=params.features.engineered,
        dataset=dataset,
        training_duration_seconds=duration,
        repo_root=repo_root,
        dvc_hash=dvc_tracked_hash(source_train_csv or manifest_path.parent / "train.csv"),
    )
    write_json(output_dir / METADATA_FILE, metadata)
    LOGGER.info(
        "trained %s %s on %s (%d rows) in %.3fs -> %s (%d bytes)",
        metadata["config"],
        metadata["architecture"],
        metadata["dataset_version"],
        len(frame),
        duration,
        model_path,
        metadata["artifact_size_bytes"],
    )
    return metadata


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    parser = argparse.ArgumentParser(description="Train the configured model on the active data.")
    parser.add_argument("--train", type=Path, default=PROCESSED_DIR / "train.csv")
    parser.add_argument("--manifest", type=Path, default=TRAIN_DIR / "manifest.json")
    parser.add_argument("--output-dir", type=Path, default=MODELS_DIR)
    args = parser.parse_args()
    train(args.train, args.manifest, args.output_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
