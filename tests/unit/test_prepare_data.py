"""Preparation tests: renaming, dropping identifiers/leakage, type enforcement."""

from pathlib import Path

import pandas as pd
import pytest

from ml.features import LEAKAGE_COLUMNS, NUMERIC_FEATURES, PREPARED_COLUMNS
from ml.prepare_data import clean_raw, enforce_schema, prepare, write_csv


def test_clean_raw_drops_identifiers_and_leakage(raw_frame: pd.DataFrame) -> None:
    cleaned = clean_raw(raw_frame)
    assert tuple(cleaned.columns) == PREPARED_COLUMNS
    assert "product_id" not in cleaned.columns
    assert not set(LEAKAGE_COLUMNS) & set(cleaned.columns)
    assert len(cleaned) == len(raw_frame)


def test_clean_raw_types(raw_frame: pd.DataFrame) -> None:
    cleaned = clean_raw(raw_frame)
    for col in NUMERIC_FEATURES:
        assert cleaned[col].dtype == "float64", col
    assert cleaned["machine_failure"].dtype == "int64"
    assert cleaned["udi"].dtype == "int64"
    assert set(cleaned["product_type"]) <= {"L", "M", "H"}


def test_clean_raw_preserves_values(raw_frame: pd.DataFrame) -> None:
    cleaned = clean_raw(raw_frame)
    assert cleaned["torque"].tolist() == raw_frame["Torque [Nm]"].astype(float).tolist()
    assert cleaned["machine_failure"].tolist() == raw_frame["Machine failure"].tolist()


def test_clean_raw_requires_full_raw_schema(raw_frame: pd.DataFrame) -> None:
    with pytest.raises(ValueError, match="missing columns"):
        clean_raw(raw_frame.drop(columns=["Type"]))


def test_enforce_schema_reorders_and_rejects_missing(raw_frame: pd.DataFrame) -> None:
    cleaned = clean_raw(raw_frame)
    shuffled = cleaned[list(reversed(cleaned.columns))]
    assert tuple(enforce_schema(shuffled).columns) == PREPARED_COLUMNS
    with pytest.raises(ValueError, match="missing columns"):
        enforce_schema(cleaned.drop(columns=["torque"]))


def test_write_csv_uses_lf_line_endings(tmp_path: Path, raw_frame: pd.DataFrame) -> None:
    path = tmp_path / "out" / "data.csv"
    write_csv(clean_raw(raw_frame).head(5), path)
    content = path.read_bytes()
    assert b"\r\n" not in content
    assert content.count(b"\n") == 6


def test_prepare_writes_train_and_validation(tmp_path: Path, raw_frame: pd.DataFrame) -> None:
    cleaned = clean_raw(raw_frame)
    train_csv, val_csv = tmp_path / "train.csv", tmp_path / "validation.csv"
    cleaned.iloc[:700].to_csv(train_csv, index=False)
    cleaned.iloc[700:].to_csv(val_csv, index=False)
    outputs = prepare(train_csv, val_csv, tmp_path / "processed")
    assert set(outputs) == {"train", "validation"}
    assert len(pd.read_csv(outputs["train"])) == 700
    assert tuple(pd.read_csv(outputs["validation"]).columns) == PREPARED_COLUMNS
