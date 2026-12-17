"""Automatic data validation: schema, types, missing values, categories, ranges, target.

Two schemas are validated:

* ``raw``      : the UCI CSV as downloaded (14 columns, original names);
* ``prepared`` : any split / training / processed file (``ml.features.PREPARED_COLUMNS``).

Every check produces a ``CheckResult``. A failed check of severity ``error`` makes the
dataset invalid (CLI exit code 1, which stops the DVC/CT pipeline). Severity ``warning``
documents a known property of the data without blocking it.

Usage:
    python -m ml.validate_data --stage raw
    python -m ml.validate_data --stage splits
    python -m ml.validate_data --stage train
    python -m ml.validate_data --stage all
"""

import argparse
import json
import logging
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Literal

import numpy as np
import pandas as pd

from ml.config import RAW_CSV, SPLIT_NAMES, SPLITS_DIR, TRAIN_DIR, VALIDATION_REPORTS_DIR
from ml.features import (
    CATEGORICAL_FEATURES,
    FEATURE_BOUNDS,
    ID_COLUMNS,
    LEAKAGE_COLUMNS,
    NUMERIC_FEATURES,
    PREPARED_COLUMNS,
    PRODUCT_TYPES,
    RAW_COLUMNS,
    RENAME_MAP,
    ROW_ID,
    TARGET,
)

LOGGER = logging.getLogger(__name__)
Severity = Literal["error", "warning"]
MIN_ROWS = 100


@dataclass
class CheckResult:
    """Outcome of one validation check."""

    name: str
    passed: bool
    severity: Severity
    message: str
    details: dict[str, Any] = field(default_factory=dict)


@dataclass
class ValidationReport:
    """All checks run on one dataset."""

    dataset: str
    schema: str
    n_rows: int
    n_columns: int
    checks: list[CheckResult] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        """True when no error-severity check failed."""
        return all(c.passed for c in self.checks if c.severity == "error")

    @property
    def errors(self) -> list[CheckResult]:
        return [c for c in self.checks if not c.passed and c.severity == "error"]

    def add(
        self,
        name: str,
        passed: bool,
        message: str,
        severity: Severity = "error",
        **details: Any,
    ) -> None:
        self.checks.append(CheckResult(name, bool(passed), severity, message, details))

    def to_dict(self) -> dict[str, Any]:
        return {
            "dataset": self.dataset,
            "schema": self.schema,
            "passed": self.passed,
            "n_rows": self.n_rows,
            "n_columns": self.n_columns,
            "n_errors": len(self.errors),
            "checks": [asdict(c) for c in self.checks],
        }


def _to_python(value: Any) -> Any:
    """Convert numpy scalars so that reports are JSON-serializable."""
    return value.item() if isinstance(value, np.generic) else value


def _check_columns(
    report: ValidationReport, frame: pd.DataFrame, expected: tuple[str, ...]
) -> bool:
    missing = [c for c in expected if c not in frame.columns]
    unexpected = [c for c in frame.columns if c not in expected]
    ok = not missing and not unexpected
    report.add(
        "columns",
        ok,
        "exact expected columns" if ok else "column set differs from the schema",
        missing=missing,
        unexpected=unexpected,
    )
    return not missing


def _check_common(report: ValidationReport, frame: pd.DataFrame, cols: dict[str, str]) -> None:
    """Checks shared by both schemas. ``cols`` maps logical names to actual column names."""
    report.add("min_rows", len(frame) >= MIN_ROWS, f"at least {MIN_ROWS} rows", rows=len(frame))

    n_missing = frame.isna().sum()
    report.add(
        "no_missing_values",
        int(n_missing.sum()) == 0,
        "no missing values",
        per_column={k: int(v) for k, v in n_missing.items() if v},
    )

    numeric_cols = [cols[c] for c in NUMERIC_FEATURES]
    non_numeric = [c for c in numeric_cols if not pd.api.types.is_numeric_dtype(frame[c])]
    report.add("numeric_dtypes", not non_numeric, "numeric features are numeric", bad=non_numeric)
    if non_numeric:
        return

    values = frame[numeric_cols].to_numpy(dtype="float64")
    n_non_finite = int((~np.isfinite(values) & ~np.isnan(values)).sum())
    report.add("finite_values", n_non_finite == 0, "no infinite values", count=n_non_finite)

    out_of_bounds = {}
    for logical, (low, high) in FEATURE_BOUNDS.items():
        col = frame[cols[logical]]
        bad = int(((col < low) | (col > high)).sum())
        if bad:
            out_of_bounds[logical] = {"rows": bad, "bounds": [low, high]}
    report.add(
        "plausibility_bounds",
        not out_of_bounds,
        "numeric features within physical plausibility bounds",
        violations=out_of_bounds,
    )

    air, process = frame[cols["air_temperature"]], frame[cols["process_temperature"]]
    inverted = int((process < air).sum())
    report.add(
        "process_temperature_ge_air",
        inverted == 0,
        "process temperature >= air temperature",
        rows=inverted,
    )

    category = frame[cols["product_type"]]
    invalid = sorted({str(v) for v in category.dropna().unique()} - set(PRODUCT_TYPES))
    report.add(
        "product_type_categories", not invalid, f"product_type in {PRODUCT_TYPES}", invalid=invalid
    )

    target = frame[cols[TARGET]]
    target_values = sorted(_to_python(v) for v in target.dropna().unique())
    report.add(
        "target_binary", set(target_values) <= {0, 1}, "target in {0, 1}", values=target_values
    )
    report.add(
        "target_both_classes",
        set(target_values) == {0, 1},
        "both classes present",
        values=target_values,
    )
    counts = target.value_counts().to_dict()
    report.add(
        "class_balance",
        True,
        "class distribution (informational)",
        severity="warning",
        counts={int(k): int(v) for k, v in counts.items()},
        failure_rate=round(float(target.mean()), 6),
    )

    row_id = cols[ROW_ID]
    dup_ids = int(frame[row_id].duplicated().sum())
    report.add("unique_row_id", dup_ids == 0, f"'{row_id}' is unique", duplicates=dup_ids)
    dup_rows = int(frame.duplicated().sum())
    report.add("no_duplicate_rows", dup_rows == 0, "no fully duplicated rows", duplicates=dup_rows)


def validate_raw(frame: pd.DataFrame, dataset: str = "raw") -> ValidationReport:
    """Validate the raw UCI file (original column names)."""
    report = ValidationReport(dataset, "raw", len(frame), frame.shape[1])
    if not _check_columns(report, frame, RAW_COLUMNS):
        return report
    inverse = {v: k for k, v in RENAME_MAP.items()}
    _check_common(report, frame, inverse)

    flags = [inverse[c] for c in LEAKAGE_COLUMNS]
    non_binary = [c for c in flags if not set(frame[c].dropna().unique()) <= {0, 1}]
    report.add(
        "failure_mode_flags_binary", not non_binary, "failure-mode flags in {0, 1}", bad=non_binary
    )

    # Known property of AI4I 2020, documented rather than "fixed": the target is kept as-is.
    target = frame[inverse[TARGET]]
    any_mode = frame[flags].sum(axis=1) > 0
    report.add(
        "target_failure_mode_consistency",
        True,
        "rows where target and failure-mode flags disagree (informational)",
        severity="warning",
        failure_without_mode=int(((target == 1) & ~any_mode).sum()),
        mode_without_failure=int(((target == 0) & any_mode).sum()),
        multi_mode_rows=int((frame[flags].sum(axis=1) > 1).sum()),
    )
    return report


def validate_prepared(frame: pd.DataFrame, dataset: str) -> ValidationReport:
    """Validate a prepared file (split, training set or processed data)."""
    report = ValidationReport(dataset, "prepared", len(frame), frame.shape[1])
    forbidden = sorted((set(LEAKAGE_COLUMNS) | (set(ID_COLUMNS) - {ROW_ID})) & set(frame.columns))
    report.add(
        "no_leakage_or_identifier_columns",
        not forbidden,
        "no failure-mode flag nor product_id in prepared data",
        found=forbidden,
    )
    if not _check_columns(report, frame, PREPARED_COLUMNS):
        return report
    _check_common(report, frame, {c: c for c in PREPARED_COLUMNS})
    non_string = [c for c in CATEGORICAL_FEATURES if pd.api.types.is_numeric_dtype(frame[c])]
    report.add(
        "categorical_dtypes", not non_string, "categorical features are strings", bad=non_string
    )
    return report


def check_disjoint(frames: dict[str, pd.DataFrame]) -> dict[str, int]:
    """Return the number of shared row ids for every pair of partitions."""
    names = list(frames)
    overlaps = {}
    for i, first in enumerate(names):
        for second in names[i + 1 :]:
            shared = set(frames[first][ROW_ID]) & set(frames[second][ROW_ID])
            overlaps[f"{first}&{second}"] = len(shared)
    return overlaps


def write_report(report: ValidationReport, output_dir: Path = VALIDATION_REPORTS_DIR) -> Path:
    """Write the report as JSON and return its path."""
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / f"{report.dataset}.json"
    path.write_text(json.dumps(report.to_dict(), indent=2) + "\n", encoding="utf-8")
    return path


def _log(report: ValidationReport) -> None:
    status = "PASSED" if report.passed else "FAILED"
    LOGGER.info(
        "validation %s: %s (%d rows, %d checks)",
        report.dataset,
        status,
        report.n_rows,
        len(report.checks),
    )
    for check in report.errors:
        LOGGER.error("  %s: %s %s", check.name, check.message, check.details)


def run(stage: str, output_dir: Path = VALIDATION_REPORTS_DIR) -> bool:
    """Validate the requested stage(s); return True when everything passed."""
    reports: list[ValidationReport] = []
    if stage in ("raw", "all"):
        reports.append(validate_raw(pd.read_csv(RAW_CSV)))
    if stage in ("splits", "all"):
        splits = {name: pd.read_csv(SPLITS_DIR / f"{name}.csv") for name in SPLIT_NAMES}
        reports.extend(validate_prepared(frame, name) for name, frame in splits.items())
        overlaps = check_disjoint(splits)
        disjoint = ValidationReport(
            "splits_disjointness", "prepared", sum(map(len, splits.values())), 0
        )
        disjoint.add(
            "partitions_disjoint", not any(overlaps.values()), "no shared row id", overlaps=overlaps
        )
        reports.append(disjoint)
    if stage in ("train", "all"):
        train = pd.read_csv(TRAIN_DIR / "train.csv")
        reports.append(validate_prepared(train, "train"))
        held_out = {n: pd.read_csv(SPLITS_DIR / f"{n}.csv") for n in ("validation", "test")}
        overlaps = check_disjoint({"train": train, **held_out})
        isolation = ValidationReport("train_isolation", "prepared", len(train), 0)
        isolation.add(
            "train_disjoint_from_heldout",
            overlaps["train&validation"] == 0 and overlaps["train&test"] == 0,
            "training set shares no row with validation/test",
            overlaps=overlaps,
        )
        reports.append(isolation)

    for report in reports:
        write_report(report, output_dir)
        _log(report)
    return all(r.passed for r in reports)


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    parser = argparse.ArgumentParser(description="Validate MaintenanceOps datasets.")
    parser.add_argument("--stage", choices=["raw", "splits", "train", "all"], default="all")
    parser.add_argument("--output-dir", type=Path, default=VALIDATION_REPORTS_DIR)
    args = parser.parse_args()
    return 0 if run(args.stage, output_dir=args.output_dir) else 1


if __name__ == "__main__":
    sys.exit(main())
