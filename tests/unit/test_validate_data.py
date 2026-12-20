"""Data validation tests: every rule must accept valid data and reject what it targets."""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from ml import validate_data as vd
from ml.features import PREPARED_COLUMNS
from ml.prepare_data import clean_raw


def failed(report: vd.ValidationReport) -> set[str]:
    return {c.name for c in report.errors}


def test_valid_raw_passes(raw_frame: pd.DataFrame) -> None:
    report = vd.validate_raw(raw_frame)
    assert report.passed, failed(report)
    assert report.n_rows == len(raw_frame)


def test_valid_prepared_passes(raw_frame: pd.DataFrame) -> None:
    report = vd.validate_prepared(clean_raw(raw_frame), "prepared")
    assert report.passed, failed(report)


@pytest.mark.parametrize(
    ("mutation", "expected_check"),
    [
        (lambda d: d.drop(columns=["Torque [Nm]"]), "columns"),
        (lambda d: d.assign(extra=1), "columns"),
        (
            lambda d: d.assign(**{"Torque [Nm]": d["Torque [Nm]"].mask(d.index == 3)}),
            "no_missing_values",
        ),
        (lambda d: d.assign(**{"Torque [Nm]": "high"}), "numeric_dtypes"),
        (
            lambda d: d.assign(
                **{"Torque [Nm]": d["Torque [Nm]"].replace(d["Torque [Nm]"].iloc[5], np.inf)}
            ),
            "finite_values",
        ),
        (lambda d: d.assign(**{"Tool wear [min]": -5}), "plausibility_bounds"),
        (lambda d: d.assign(**{"Rotational speed [rpm]": 0}), "plausibility_bounds"),
        (
            lambda d: d.assign(**{"Process temperature [K]": d["Air temperature [K]"] - 1}),
            "process_temperature_ge_air",
        ),
        (lambda d: d.assign(Type=d["Type"].replace("M", "X")), "product_type_categories"),
        (lambda d: d.assign(**{"Machine failure": d["Machine failure"] * 2}), "target_binary"),
        (lambda d: d.assign(**{"Machine failure": 0}), "target_both_classes"),
        (lambda d: d.assign(UDI=1), "unique_row_id"),
        (lambda d: pd.concat([d, d.iloc[[0]]], ignore_index=True), "no_duplicate_rows"),
        (lambda d: d.assign(TWF=2), "failure_mode_flags_binary"),
        (lambda d: d.head(50), "min_rows"),
    ],
)
def test_raw_rule_rejects_targeted_defect(
    raw_frame: pd.DataFrame, mutation, expected_check: str
) -> None:
    report = vd.validate_raw(mutation(raw_frame.copy()))
    assert not report.passed
    assert expected_check in failed(report)


def test_prepared_rejects_leakage_and_product_id(raw_frame: pd.DataFrame) -> None:
    prepared = clean_raw(raw_frame).assign(twf=0, product_id="L1")
    report = vd.validate_prepared(prepared, "leaky")
    assert "no_leakage_or_identifier_columns" in failed(report)
    leak = next(c for c in report.checks if c.name == "no_leakage_or_identifier_columns")
    assert leak.details["found"] == ["product_id", "twf"]


def test_prepared_rejects_numeric_category(raw_frame: pd.DataFrame) -> None:
    prepared = clean_raw(raw_frame).assign(product_type=1)
    assert "categorical_dtypes" in failed(vd.validate_prepared(prepared, "bad_cat"))


def test_failure_mode_inconsistency_is_a_warning_not_an_error(raw_frame: pd.DataFrame) -> None:
    frame = raw_frame.copy()
    frame.loc[frame["Machine failure"] == 0, "RNF"] = 1  # mode without failure
    report = vd.validate_raw(frame)
    assert report.passed
    check = next(c for c in report.checks if c.name == "target_failure_mode_consistency")
    assert check.severity == "warning"
    assert check.details["mode_without_failure"] > 0


def test_check_disjoint_counts_shared_ids() -> None:
    frames = {
        "a": pd.DataFrame({"udi": [1, 2, 3]}),
        "b": pd.DataFrame({"udi": [3, 4]}),
        "c": pd.DataFrame({"udi": [5]}),
    }
    assert vd.check_disjoint(frames) == {"a&b": 1, "a&c": 0, "b&c": 0}


def test_report_serialization(tmp_path: Path, raw_frame: pd.DataFrame) -> None:
    path = vd.write_report(vd.validate_raw(raw_frame, "sample"), tmp_path)
    content = json.loads(path.read_text(encoding="utf-8"))
    assert content["dataset"] == "sample"
    assert content["passed"] is True
    assert content["n_errors"] == 0


def test_run_all_stages_on_generated_files(
    tmp_path: Path, raw_frame: pd.DataFrame, monkeypatch
) -> None:
    """End-to-end validation CLI on a temporary project layout."""
    from ml.split_data import split_dataset

    raw_csv = tmp_path / "raw.csv"
    raw_frame.to_csv(raw_csv, index=False)
    splits_dir, train_dir = tmp_path / "splits", tmp_path / "train"
    splits_dir.mkdir()
    train_dir.mkdir()
    parts = split_dataset(clean_raw(raw_frame), 0.15, 0.15, 0.7, seed=1)
    for name, part in parts.items():
        part.to_csv(splits_dir / f"{name}.csv", index=False)
    parts["train_pool_d1"].to_csv(train_dir / "train.csv", index=False)

    monkeypatch.setattr(vd, "RAW_CSV", raw_csv)
    monkeypatch.setattr(vd, "SPLITS_DIR", splits_dir)
    monkeypatch.setattr(vd, "TRAIN_DIR", train_dir)
    assert vd.run("all", output_dir=tmp_path / "reports")
    assert (tmp_path / "reports" / "splits_disjointness.json").exists()

    # A training set leaking validation rows must be rejected.
    pd.concat([parts["train_pool_d1"], parts["validation"].head(3)]).to_csv(
        train_dir / "train.csv", index=False
    )
    assert not vd.run("train", output_dir=tmp_path / "reports")


def test_prepared_columns_constant_matches_cleaned_frame(raw_frame: pd.DataFrame) -> None:
    assert tuple(clean_raw(raw_frame).columns) == PREPARED_COLUMNS
