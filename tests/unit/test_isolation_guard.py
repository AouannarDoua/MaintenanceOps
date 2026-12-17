"""The real-artifact guard of ``tests/conftest.py`` detects changes and is active."""

import os
from pathlib import Path

from tests.conftest import fingerprint


def test_fingerprint_detects_added_and_modified_files(tmp_path: Path) -> None:
    (tmp_path / "models").mkdir()
    model = tmp_path / "models" / "model.joblib"
    model.write_bytes(b"a")
    before = fingerprint(tmp_path, ("models", "missing.db"))
    assert list(before) == ["models/model.joblib"]
    model.write_bytes(b"ab")
    (tmp_path / "models" / "new.json").write_text("{}", encoding="utf-8")
    after = fingerprint(tmp_path, ("models", "missing.db"))
    assert after["models/model.joblib"] != before["models/model.joblib"]
    assert "models/new.json" in after


def test_services_point_to_temporary_locations() -> None:
    assert os.environ["MLFLOW_TRACKING_URI"].startswith("sqlite:///")
    assert "127.0.0.1:5000" not in os.environ["MLFLOW_TRACKING_URI"]
    assert os.environ["DATABASE_URL"] == "sqlite://"
    assert "no_bundle" in os.environ["MODEL_DIR"]
