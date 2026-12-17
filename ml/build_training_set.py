"""Build the active training set ``data/train/train.csv`` from the frozen pools.

* D1 = ``train_pool_d1``                         (initial version)
* D2 = ``train_pool_d1`` + ``train_pool_reserve`` (scenario A: data change)

Validation and test sets are never touched. Changing D1 -> D2 changes the bytes of
``train.csv`` and therefore its DVC hash, which is what triggers Continuous Training.

Usage:
    python -m ml.build_training_set --version D1
    python -m ml.build_training_set --version D2
"""

import argparse
import json
import logging
import sys
from pathlib import Path

import pandas as pd

from ml.config import DATASET_VERSIONS, SPLITS_DIR, TRAIN_DIR
from ml.features import ROW_ID, TARGET
from ml.prepare_data import enforce_schema, write_csv
from ml.split_data import file_sha256
from ml.validate_data import check_disjoint, validate_prepared

LOGGER = logging.getLogger(__name__)
COMPOSITION = {
    "D1": ("train_pool_d1",),
    "D2": ("train_pool_d1", "train_pool_reserve"),
}


def build_training_set(
    version: str,
    splits_dir: Path = SPLITS_DIR,
    output_dir: Path = TRAIN_DIR,
) -> dict:
    """Assemble, validate and write the requested dataset version; return its manifest."""
    if version not in DATASET_VERSIONS:
        raise ValueError(f"unknown dataset version '{version}', expected one of {DATASET_VERSIONS}")

    sources = COMPOSITION[version]
    parts = [pd.read_csv(splits_dir / f"{name}.csv") for name in sources]
    train = enforce_schema(pd.concat(parts, ignore_index=True)).sort_values(ROW_ID)
    train = train.reset_index(drop=True)

    report = validate_prepared(train, f"train_{version}")
    if not report.passed:
        raise ValueError(f"{version} failed validation: {[c.name for c in report.errors]}")
    held_out = {n: pd.read_csv(splits_dir / f"{n}.csv") for n in ("validation", "test")}
    overlaps = check_disjoint({"train": train, **held_out})
    if overlaps["train&validation"] or overlaps["train&test"]:
        raise RuntimeError(f"training set overlaps held-out data: {overlaps}")

    path = output_dir / "train.csv"
    write_csv(train, path)
    manifest = {
        "dataset_version": version,
        "composition": list(sources),
        "rows": int(len(train)),
        "failures": int(train[TARGET].sum()),
        "failure_rate": round(float(train[TARGET].mean()), 6),
        "sha256": file_sha256(path),
        "source_sha256": {name: file_sha256(splits_dir / f"{name}.csv") for name in sources},
    }
    (output_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    LOGGER.info(
        "built %s: %d rows, %d failures -> %s", version, len(train), manifest["failures"], path
    )
    return manifest


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    parser = argparse.ArgumentParser(description="Build the active training set (D1 or D2).")
    parser.add_argument("--version", choices=DATASET_VERSIONS, required=True)
    parser.add_argument("--splits-dir", type=Path, default=SPLITS_DIR)
    parser.add_argument("--output-dir", type=Path, default=TRAIN_DIR)
    args = parser.parse_args()
    build_training_set(args.version, args.splits_dir, args.output_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
