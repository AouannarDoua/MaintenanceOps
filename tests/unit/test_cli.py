"""Command-line entry points, always run against temporary paths (never the real data)."""

import sys
from pathlib import Path

import pandas as pd
import pytest

from ml import (
    benchmark,
    build_training_set,
    compare_models,
    download_data,
    evaluate,
    evaluation_study,
    prepare_data,
    promotion,
    split_data,
    train,
    validate_data,
)


def run_main(monkeypatch, module, *args: str) -> int | None:
    monkeypatch.setattr(sys, "argv", [module.__name__, *args])
    return module.main()


def test_split_then_build_then_prepare_cli(tmp_path: Path, raw_csv: Path, monkeypatch) -> None:
    splits, train, processed = tmp_path / "splits", tmp_path / "train", tmp_path / "processed"

    assert (
        run_main(monkeypatch, split_data, "--raw", str(raw_csv), "--output-dir", str(splits)) == 0
    )
    # Frozen: a second run is refused with exit code 1.
    assert (
        run_main(monkeypatch, split_data, "--raw", str(raw_csv), "--output-dir", str(splits)) == 1
    )

    assert (
        run_main(
            monkeypatch,
            build_training_set,
            "--version",
            "D1",
            "--splits-dir",
            str(splits),
            "--output-dir",
            str(train),
        )
        == 0
    )
    run_main(
        monkeypatch,
        prepare_data,
        "--train",
        str(train / "train.csv"),
        "--validation",
        str(splits / "validation.csv"),
        "--output-dir",
        str(processed),
    )
    assert len(pd.read_csv(processed / "train.csv")) == len(pd.read_csv(train / "train.csv"))


def test_validate_cli_exit_codes(tmp_path: Path, raw_frame: pd.DataFrame, monkeypatch) -> None:
    good, bad = tmp_path / "good.csv", tmp_path / "bad.csv"
    raw_frame.to_csv(good, index=False)
    raw_frame.assign(Type="Z").to_csv(bad, index=False)
    reports = str(tmp_path / "reports")

    monkeypatch.setattr(validate_data, "RAW_CSV", good)
    assert run_main(monkeypatch, validate_data, "--stage", "raw", "--output-dir", reports) == 0
    monkeypatch.setattr(validate_data, "RAW_CSV", bad)
    assert run_main(monkeypatch, validate_data, "--stage", "raw", "--output-dir", reports) == 1
    assert (tmp_path / "reports" / "raw.json").exists()


def test_download_cli(tmp_path: Path, monkeypatch) -> None:
    from tests.unit.test_download_data import CSV, FakeResponse, make_zip

    monkeypatch.setattr(
        download_data.requests,
        "get",
        lambda url, timeout: FakeResponse(make_zip({"ai4i2020.csv": CSV})),
    )
    monkeypatch.setattr(download_data, "EXPECTED_CSV_SHA256", download_data.sha256_bytes(CSV))
    output = tmp_path / "raw.csv"
    run_main(
        monkeypatch,
        download_data,
        "--output",
        str(output),
        "--provenance",
        str(tmp_path / "p.json"),
    )
    assert output.read_bytes() == CSV


def test_evaluate_cli(trained, tmp_path: Path, monkeypatch) -> None:
    args = ["--model-dir", str(trained["models"]), "--validation", str(trained["validation"])]
    assert (
        run_main(monkeypatch, evaluate, *args, "--metrics-dir", str(tmp_path), "--no-figures") == 0
    )
    assert (tmp_path / "validation.json").exists()


def test_train_cli(tmp_path: Path, raw_csv: Path, monkeypatch) -> None:
    splits, train_dir, out = tmp_path / "splits", tmp_path / "train", tmp_path / "models"
    split_data.create_splits(raw_csv=raw_csv, output_dir=splits)
    build_training_set.build_training_set("D1", splits, train_dir)
    args = ["--train", str(train_dir / "train.csv"), "--manifest", str(train_dir / "manifest.json")]
    assert run_main(monkeypatch, train, *args, "--output-dir", str(out)) == 0
    assert (out / "model.joblib").exists()
    assert (out / "metadata.json").exists()


@pytest.mark.parametrize(
    "module",
    [
        split_data,
        build_training_set,
        prepare_data,
        validate_data,
        download_data,
        train,
        compare_models,
        evaluate,
        evaluation_study,
        benchmark,
        promotion,
    ],
)
def test_cli_help(module, monkeypatch, capsys) -> None:
    with pytest.raises(SystemExit) as exc:
        run_main(monkeypatch, module, "--help")
    assert exc.value.code == 0
    assert "usage" in capsys.readouterr().out
