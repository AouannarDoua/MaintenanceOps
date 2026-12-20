"""D1 / D2 training set tests."""

import json
from pathlib import Path

import pandas as pd
import pytest

from ml.build_training_set import build_training_set
from ml.split_data import create_splits


@pytest.fixture
def splits_dir(tmp_path: Path, raw_csv: Path) -> Path:
    out = tmp_path / "splits"
    create_splits(raw_csv=raw_csv, output_dir=out)
    return out


def ids(path: Path) -> set[int]:
    return set(pd.read_csv(path)["udi"])


def test_d1_is_the_d1_pool(tmp_path: Path, splits_dir: Path) -> None:
    manifest = build_training_set("D1", splits_dir, tmp_path / "train")
    assert ids(tmp_path / "train" / "train.csv") == ids(splits_dir / "train_pool_d1.csv")
    assert manifest["dataset_version"] == "D1"
    assert manifest["composition"] == ["train_pool_d1"]


def test_d2_is_d1_plus_reserve(tmp_path: Path, splits_dir: Path) -> None:
    d1 = build_training_set("D1", splits_dir, tmp_path / "d1")
    d2 = build_training_set("D2", splits_dir, tmp_path / "d2")
    d1_ids, d2_ids = ids(tmp_path / "d1" / "train.csv"), ids(tmp_path / "d2" / "train.csv")
    assert d1_ids < d2_ids
    assert d2_ids - d1_ids == ids(splits_dir / "train_pool_reserve.csv")
    assert d2["rows"] == d1["rows"] + len(pd.read_csv(splits_dir / "train_pool_reserve.csv"))
    assert d1["sha256"] != d2["sha256"]  # a data change produces a new hash


@pytest.mark.parametrize("version", ["D1", "D2"])
def test_training_set_never_contains_held_out_rows(
    tmp_path: Path, splits_dir: Path, version: str
) -> None:
    build_training_set(version, splits_dir, tmp_path / "train")
    train_ids = ids(tmp_path / "train" / "train.csv")
    assert not train_ids & ids(splits_dir / "validation.csv")
    assert not train_ids & ids(splits_dir / "test.csv")


def test_manifest_written(tmp_path: Path, splits_dir: Path) -> None:
    build_training_set("D1", splits_dir, tmp_path / "train")
    manifest = json.loads((tmp_path / "train" / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["rows"] > 0
    assert 0 < manifest["failure_rate"] < 1


def test_unknown_version_rejected(tmp_path: Path, splits_dir: Path) -> None:
    with pytest.raises(ValueError, match="unknown dataset version"):
        build_training_set("D3", splits_dir, tmp_path / "train")


def test_contaminated_pool_is_rejected(tmp_path: Path, splits_dir: Path) -> None:
    pool = pd.read_csv(splits_dir / "train_pool_d1.csv")
    leaked = pd.concat([pool, pd.read_csv(splits_dir / "test.csv").head(2)])
    leaked.to_csv(splits_dir / "train_pool_d1.csv", index=False)
    with pytest.raises(RuntimeError, match="overlaps held-out"):
        build_training_set("D1", splits_dir, tmp_path / "train")
