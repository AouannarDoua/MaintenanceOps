"""ONE-TIME frozen, stratified and reproducible split of the AI4I 2020 dataset.

    10,000 rows
    ├── test        15 %  -> final report only, never selection / promotion
    ├── validation  15 %  -> fixed comparison set for every model version
    └── pool        70 %
        ├── train_pool_d1       70 % of pool -> D1 (initial training set)
        └── train_pool_reserve  30 % of pool -> added to D1 to build D2 (scenario A)

Every split is stratified on ``machine_failure`` with a fixed seed. The script refuses to
overwrite existing split files (they are frozen); ``--force`` exists only to rebuild them
from scratch, which would invalidate every comparison made so far.

Usage:
    python -m ml.split_data
"""

import argparse
import hashlib
import json
import logging
import sys
from pathlib import Path

import pandas as pd
from sklearn.model_selection import train_test_split

from ml.config import RAW_CSV, SPLIT_NAMES, SPLITS_DIR, load_params
from ml.features import ROW_ID, TARGET
from ml.prepare_data import clean_raw, load_raw, write_csv
from ml.validate_data import check_disjoint, validate_prepared, validate_raw

LOGGER = logging.getLogger(__name__)
MANIFEST_NAME = "split_manifest.json"


def split_dataset(
    frame: pd.DataFrame,
    validation_size: float,
    test_size: float,
    d1_fraction_of_pool: float,
    seed: int,
) -> dict[str, pd.DataFrame]:
    """Split a prepared frame into the four frozen partitions (sorted by row id)."""
    remaining, test = train_test_split(
        frame, test_size=test_size, stratify=frame[TARGET], random_state=seed
    )
    pool, validation = train_test_split(
        remaining,
        test_size=validation_size / (1.0 - test_size),
        stratify=remaining[TARGET],
        random_state=seed,
    )
    d1, reserve = train_test_split(
        pool, train_size=d1_fraction_of_pool, stratify=pool[TARGET], random_state=seed
    )
    parts = {
        "train_pool_d1": d1,
        "train_pool_reserve": reserve,
        "validation": validation,
        "test": test,
    }
    return {name: part.sort_values(ROW_ID).reset_index(drop=True) for name, part in parts.items()}


def file_sha256(path: Path) -> str:
    """SHA-256 of a file's bytes."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def summarize(parts: dict[str, pd.DataFrame]) -> dict[str, dict[str, float]]:
    """Rows, failures and failure rate of every partition."""
    return {
        name: {
            "rows": int(len(part)),
            "failures": int(part[TARGET].sum()),
            "failure_rate": round(float(part[TARGET].mean()), 6),
        }
        for name, part in parts.items()
    }


def create_splits(
    raw_csv: Path = RAW_CSV, output_dir: Path = SPLITS_DIR, force: bool = False
) -> dict:
    """Validate raw data, split it, validate and write the partitions plus a manifest."""
    existing = [output_dir / f"{n}.csv" for n in SPLIT_NAMES if (output_dir / f"{n}.csv").exists()]
    if existing and not force:
        raise FileExistsError(
            f"frozen split files already exist ({[p.name for p in existing]}); "
            "they must not be regenerated. Use --force only to rebuild everything from scratch."
        )

    params = load_params()
    raw = load_raw(raw_csv)
    raw_report = validate_raw(raw)
    if not raw_report.passed:
        raise ValueError(f"raw data validation failed: {[c.name for c in raw_report.errors]}")

    prepared = clean_raw(raw)
    parts = split_dataset(
        prepared,
        validation_size=params.split.validation_size,
        test_size=params.split.test_size,
        d1_fraction_of_pool=params.split.d1_fraction_of_pool,
        seed=params.seed,
    )

    overlaps = check_disjoint(parts)
    if any(overlaps.values()):
        raise RuntimeError(f"partitions overlap: {overlaps}")
    if sum(len(p) for p in parts.values()) != len(prepared):
        raise RuntimeError("partitions do not cover the full dataset exactly once")
    for name, part in parts.items():
        report = validate_prepared(part, name)
        if not report.passed:
            raise ValueError(f"split '{name}' failed validation: {[c.name for c in report.errors]}")

    hashes = {}
    for name, part in parts.items():
        path = output_dir / f"{name}.csv"
        write_csv(part, path)
        hashes[name] = file_sha256(path)

    manifest = {
        "source": {"file": raw_csv.name, "sha256": file_sha256(raw_csv), "rows": len(raw)},
        "seed": params.seed,
        "params": params.split.model_dump(),
        "stratified_on": TARGET,
        "partitions": summarize(parts),
        "sha256": hashes,
        "overlaps": overlaps,
        "usage": {
            "train_pool_d1": "D1 training set",
            "train_pool_reserve": "appended to D1 to build D2 (scenario A)",
            "validation": "fixed set for model comparison and promotion",
            "test": "final report only - never training, selection or promotion",
        },
    }
    (output_dir / MANIFEST_NAME).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    LOGGER.info("splits written to %s: %s", output_dir, manifest["partitions"])
    return manifest


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    parser = argparse.ArgumentParser(description="Create the frozen stratified splits (one time).")
    parser.add_argument("--raw", type=Path, default=RAW_CSV)
    parser.add_argument("--output-dir", type=Path, default=SPLITS_DIR)
    parser.add_argument("--force", action="store_true", help="Rebuild existing frozen splits.")
    args = parser.parse_args()
    try:
        create_splits(raw_csv=args.raw, output_dir=args.output_dir, force=args.force)
    except FileExistsError as exc:
        LOGGER.error("%s", exc)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
