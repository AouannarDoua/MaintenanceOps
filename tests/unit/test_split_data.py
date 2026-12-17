"""Frozen split tests: proportions, stratification, disjointness, reproducibility, freezing."""

import json
from pathlib import Path

import pandas as pd
import pytest

from ml.config import SPLIT_NAMES
from ml.prepare_data import clean_raw
from ml.split_data import create_splits, split_dataset
from ml.validate_data import check_disjoint
from tests.conftest import make_raw_frame


@pytest.fixture
def prepared() -> pd.DataFrame:
    return clean_raw(make_raw_frame(n_rows=2000, failure_rate=0.05, seed=3))


def test_partition_sizes(prepared: pd.DataFrame) -> None:
    parts = split_dataset(prepared, 0.15, 0.15, 0.7, seed=42)
    sizes = {name: len(part) for name, part in parts.items()}
    assert sizes["validation"] == sizes["test"] == 300
    # sklearn floors the train fraction: 0.7 * 1400 may give 979 because of float rounding.
    assert abs(sizes["train_pool_d1"] - 980) <= 1
    assert sizes["train_pool_d1"] + sizes["train_pool_reserve"] == 1400


def test_partitions_are_disjoint_and_complete(prepared: pd.DataFrame) -> None:
    parts = split_dataset(prepared, 0.15, 0.15, 0.7, seed=42)
    assert not any(check_disjoint(parts).values())
    all_ids = sorted(pd.concat(parts.values())["udi"])
    assert all_ids == sorted(prepared["udi"])


def test_split_is_stratified(prepared: pd.DataFrame) -> None:
    parts = split_dataset(prepared, 0.15, 0.15, 0.7, seed=42)
    overall = prepared["machine_failure"].mean()
    for name, part in parts.items():
        assert part["machine_failure"].mean() == pytest.approx(overall, abs=0.01), name


def test_split_is_reproducible_and_seed_dependent(prepared: pd.DataFrame) -> None:
    first = split_dataset(prepared, 0.15, 0.15, 0.7, seed=42)
    second = split_dataset(prepared, 0.15, 0.15, 0.7, seed=42)
    other = split_dataset(prepared, 0.15, 0.15, 0.7, seed=7)
    for name in first:
        pd.testing.assert_frame_equal(first[name], second[name])
    assert not first["test"]["udi"].equals(other["test"]["udi"])


def test_create_splits_writes_files_and_manifest(tmp_path: Path, raw_csv: Path) -> None:
    out = tmp_path / "splits"
    manifest = create_splits(raw_csv=raw_csv, output_dir=out)
    for name in SPLIT_NAMES:
        assert (out / f"{name}.csv").exists()
    on_disk = json.loads((out / "split_manifest.json").read_text(encoding="utf-8"))
    assert on_disk["sha256"] == manifest["sha256"]
    assert not any(on_disk["overlaps"].values())
    assert sum(p["rows"] for p in on_disk["partitions"].values()) == on_disk["source"]["rows"]
    assert "never" in on_disk["usage"]["test"]


def test_create_splits_refuses_to_overwrite_frozen_files(tmp_path: Path, raw_csv: Path) -> None:
    out = tmp_path / "splits"
    first = create_splits(raw_csv=raw_csv, output_dir=out)
    with pytest.raises(FileExistsError, match="frozen"):
        create_splits(raw_csv=raw_csv, output_dir=out)
    rebuilt = create_splits(raw_csv=raw_csv, output_dir=out, force=True)
    assert rebuilt["sha256"] == first["sha256"]  # same seed -> byte-identical files


def test_create_splits_rejects_invalid_raw_data(tmp_path: Path) -> None:
    bad = make_raw_frame().assign(Type="Z")
    path = tmp_path / "bad.csv"
    bad.to_csv(path, index=False)
    with pytest.raises(ValueError, match="raw data validation failed"):
        create_splits(raw_csv=path, output_dir=tmp_path / "splits")
