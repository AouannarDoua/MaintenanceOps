"""Clean the raw UCI data into the project's prepared schema.

Prepared schema (``ml.features.PREPARED_COLUMNS``):
    udi | product_type | air_temperature | process_temperature | rotational_speed
        | torque | tool_wear | machine_failure

* columns renamed to snake_case;
* ``product_id`` and the leakage flags ``twf/hdf/pwf/osf/rnf`` are dropped;
* ``udi`` is kept only as a row identifier (overlap checks, error analysis), never a feature;
* every numeric feature is cast to float64 so the model, MLflow signature and API agree
  on types (an integer column would reject a valid float input such as ``1500.0``).

Also provides the ``prepare`` step of the pipeline (CLI): it re-reads the active training
set and the fixed validation set, enforces the schema and writes ``data/processed/``.
"""

import argparse
import logging
from pathlib import Path

import pandas as pd

from ml.config import PROCESSED_DIR, SPLITS_DIR, TRAIN_DIR
from ml.features import (
    CATEGORICAL_FEATURES,
    NUMERIC_FEATURES,
    PREPARED_COLUMNS,
    RAW_COLUMNS,
    RENAME_MAP,
    ROW_ID,
    TARGET,
)

LOGGER = logging.getLogger(__name__)
CSV_OPTIONS = {"index": False, "lineterminator": "\n"}  # identical bytes on Windows and Linux


def load_raw(path: Path) -> pd.DataFrame:
    """Read the raw UCI CSV without any transformation."""
    return pd.read_csv(path)


def clean_raw(raw: pd.DataFrame) -> pd.DataFrame:
    """Rename, drop identifiers/leakage columns and enforce types."""
    missing = [col for col in RAW_COLUMNS if col not in raw.columns]
    if missing:
        raise ValueError(f"raw data is missing columns: {missing}")
    renamed = raw.rename(columns=RENAME_MAP)
    return enforce_schema(renamed[list(PREPARED_COLUMNS)])


def enforce_schema(frame: pd.DataFrame) -> pd.DataFrame:
    """Return a copy with exactly ``PREPARED_COLUMNS`` in order and canonical dtypes."""
    missing = [col for col in PREPARED_COLUMNS if col not in frame.columns]
    if missing:
        raise ValueError(f"prepared data is missing columns: {missing}")
    out = frame[list(PREPARED_COLUMNS)].copy()
    out[ROW_ID] = out[ROW_ID].astype("int64")
    for col in CATEGORICAL_FEATURES:
        out[col] = out[col].astype(str)
    for col in NUMERIC_FEATURES:
        out[col] = out[col].astype("float64")
    out[TARGET] = out[TARGET].astype("int64")
    return out


def write_csv(frame: pd.DataFrame, path: Path) -> None:
    """Write a CSV with deterministic line endings."""
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(path, **CSV_OPTIONS)


def prepare(
    train_csv: Path = TRAIN_DIR / "train.csv",
    validation_csv: Path = SPLITS_DIR / "validation.csv",
    output_dir: Path = PROCESSED_DIR,
) -> dict[str, Path]:
    """Prepare the active training set and the fixed validation set for training."""
    outputs = {}
    for name, source in (("train", train_csv), ("validation", validation_csv)):
        frame = enforce_schema(pd.read_csv(source))
        destination = output_dir / f"{name}.csv"
        write_csv(frame, destination)
        outputs[name] = destination
        LOGGER.info("prepared %s: %d rows -> %s", name, len(frame), destination)
    return outputs


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    parser = argparse.ArgumentParser(description="Prepare training and validation data.")
    parser.add_argument("--train", type=Path, default=TRAIN_DIR / "train.csv")
    parser.add_argument("--validation", type=Path, default=SPLITS_DIR / "validation.csv")
    parser.add_argument("--output-dir", type=Path, default=PROCESSED_DIR)
    args = parser.parse_args()
    prepare(args.train, args.validation, args.output_dir)


if __name__ == "__main__":
    main()
