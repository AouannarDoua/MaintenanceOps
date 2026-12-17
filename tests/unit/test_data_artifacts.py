"""Checks on the REAL frozen data artifacts.

Skipped when the data is absent (e.g. a CI job that did not run ``dvc pull``).
These tests prove the integrity and reproducibility of what is actually versioned.
"""

import hashlib
import json

import pandas as pd
import pytest

from ml.config import RAW_CSV, SPLIT_NAMES, SPLITS_DIR, TRAIN_DIR, load_params
from ml.download_data import EXPECTED_CSV_SHA256
from ml.features import FEATURES, LEAKAGE_COLUMNS, PREPARED_COLUMNS
from ml.prepare_data import clean_raw, load_raw
from ml.split_data import MANIFEST_NAME, split_dataset
from ml.validate_data import check_disjoint

pytestmark = pytest.mark.skipif(
    not (RAW_CSV.exists() and (SPLITS_DIR / MANIFEST_NAME).exists()),
    reason="real data not available (run ml.download_data / dvc pull)",
)


def sha256(path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_raw_file_matches_pinned_checksum() -> None:
    assert sha256(RAW_CSV) == EXPECTED_CSV_SHA256


def test_split_files_match_manifest() -> None:
    manifest = json.loads((SPLITS_DIR / MANIFEST_NAME).read_text(encoding="utf-8"))
    for name in SPLIT_NAMES:
        assert sha256(SPLITS_DIR / f"{name}.csv") == manifest["sha256"][name], name


def test_real_partitions_disjoint_and_complete() -> None:
    parts = {n: pd.read_csv(SPLITS_DIR / f"{n}.csv") for n in SPLIT_NAMES}
    assert not any(check_disjoint(parts).values())
    assert sorted(pd.concat(parts.values())["udi"]) == list(range(1, 10001))
    assert {n: len(p) for n, p in parts.items()} == {
        "train_pool_d1": 4900,
        "train_pool_reserve": 2100,
        "validation": 1500,
        "test": 1500,
    }


def test_real_split_is_reproducible_from_raw() -> None:
    """Re-splitting the raw data with params.yaml gives exactly the frozen partitions."""
    params = load_params()
    parts = split_dataset(
        clean_raw(load_raw(RAW_CSV)),
        params.split.validation_size,
        params.split.test_size,
        params.split.d1_fraction_of_pool,
        params.seed,
    )
    for name, part in parts.items():
        frozen = pd.read_csv(SPLITS_DIR / f"{name}.csv")
        assert part["udi"].tolist() == frozen["udi"].tolist(), name


def test_real_files_contain_no_leakage_column() -> None:
    for path in [*(SPLITS_DIR / f"{n}.csv" for n in SPLIT_NAMES), TRAIN_DIR / "train.csv"]:
        columns = tuple(pd.read_csv(path, nrows=1).columns)
        assert columns == PREPARED_COLUMNS, path.name
        assert not set(LEAKAGE_COLUMNS) & set(columns)
    assert len(FEATURES) == 6


@pytest.mark.skipif(not (TRAIN_DIR / "manifest.json").exists(), reason="training set not built")
def test_active_training_set_is_exactly_its_declared_composition() -> None:
    """D1 (phase 2) or D2 (scenario A): always the union of frozen training pools only."""
    from ml.build_training_set import COMPOSITION

    manifest = json.loads((TRAIN_DIR / "manifest.json").read_text(encoding="utf-8"))
    version = manifest["dataset_version"]
    assert version in COMPOSITION
    assert manifest["composition"] == list(COMPOSITION[version])
    assert sha256(TRAIN_DIR / "train.csv") == manifest["sha256"]
    train_ids = pd.read_csv(TRAIN_DIR / "train.csv")["udi"]
    assert train_ids.is_unique
    expected = set()
    for pool in COMPOSITION[version]:
        expected |= set(pd.read_csv(SPLITS_DIR / f"{pool}.csv")["udi"])
    assert set(train_ids) == expected
    for held_out in ("validation", "test"):
        assert not set(train_ids) & set(pd.read_csv(SPLITS_DIR / f"{held_out}.csv")["udi"])
