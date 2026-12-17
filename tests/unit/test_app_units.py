"""Unit tests of the API building blocks that need no HTTP client."""

import json
import logging
from datetime import UTC, datetime, timedelta, timezone

import pytest

from app.config import Settings
from app.db import as_utc, make_engine, to_utc_naive
from app.logs import JsonFormatter, configure_logging
from app.model_service import ModelNotReadyError, ModelService, out_of_range, score_band
from app.schemas import PredictionInput

BANDS = [
    {"low": 0.0, "high": 0.2, "n": 10, "failures": 0, "observed_failure_rate": 0.0},
    {"low": 0.2, "high": 0.6, "n": 10, "failures": 1, "observed_failure_rate": 0.1},
    {"low": 0.6, "high": 1.0, "n": 10, "failures": 5, "observed_failure_rate": 0.5},
]


def test_settings_defaults_and_cors_parsing(monkeypatch) -> None:
    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", "http://a.test, http://b.test,,")
    monkeypatch.setenv("MODEL_DIR", "/models/bundle")
    monkeypatch.delenv("DATABASE_URL", raising=False)  # set to in-memory by the session guard
    settings = Settings(_env_file=None)
    assert settings.cors_origins == ["http://a.test", "http://b.test"]
    assert settings.model_dir.as_posix() == "/models/bundle"
    assert settings.database_url.startswith("sqlite:///")
    assert Settings(_env_file=None, cors_allowed_origins="").cors_origins == []


@pytest.mark.parametrize(("score", "expected"), [(0.0, 0), (0.19, 0), (0.2, 1), (0.7, 2), (1.0, 2)])
def test_score_band_lookup(score, expected) -> None:
    assert score_band(score, BANDS) is BANDS[expected]


def test_score_band_without_bands() -> None:
    assert score_band(0.5, []) is None


def test_out_of_range_uses_training_profile() -> None:
    profile = {
        "numeric": {
            name: {"min": 0.0, "max": 10.0}
            for name in (
                "air_temperature",
                "process_temperature",
                "rotational_speed",
                "torque",
                "tool_wear",
            )
        }
    }
    row = {
        "air_temperature": 5,
        "process_temperature": 10,
        "rotational_speed": 11,
        "torque": -1,
        "tool_wear": 0,
    }
    assert [f["field"] for f in out_of_range(row, profile)] == ["rotational_speed", "torque"]


def test_model_service_reports_missing_bundle(tmp_path) -> None:
    service = ModelService(tmp_path / "absent")
    service.load()
    assert service.ready is False and "manifest.json not found" in service.load_error
    with pytest.raises(ModelNotReadyError):
        service.require()


def test_prediction_input_error_message_for_process_below_air() -> None:
    with pytest.raises(Exception, match="greater than or equal to air_temperature"):
        PredictionInput(
            product_type="L",
            air_temperature=300,
            process_temperature=299,
            rotational_speed=1500,
            torque=40,
            tool_wear=10,
        )


def test_utc_helpers() -> None:
    aware = datetime(2026, 12, 17, 12, 0, tzinfo=timezone(timedelta(hours=1)))
    assert to_utc_naive(aware) == datetime(2026, 12, 17, 11, 0)
    assert to_utc_naive(datetime(2026, 1, 1)) == datetime(2026, 1, 1)
    assert as_utc(datetime(2026, 1, 1)).tzinfo is UTC
    assert as_utc(aware).hour == 11


def test_make_engine_creates_sqlite_parent_directory(tmp_path) -> None:
    target = tmp_path / "a" / "b" / "history.db"
    engine = make_engine("sqlite:///" + target.as_posix())
    assert target.parent.is_dir() and engine.dialect.name == "sqlite"


def test_json_formatter_outputs_one_json_object() -> None:
    record = logging.LogRecord(
        "maintenanceops.test", logging.INFO, __file__, 1, "hi %s", ("x",), None
    )
    record.request_id = "r1"
    payload = json.loads(JsonFormatter().format(record))
    assert payload["message"] == "hi x" and payload["request_id"] == "r1"
    try:
        raise ValueError("boom")
    except ValueError:
        import sys

        record.exc_info = sys.exc_info()
    assert "ValueError: boom" in json.loads(JsonFormatter().format(record))["exception"]


def test_configure_logging_is_idempotent() -> None:
    logger = configure_logging("INFO")
    configure_logging("DEBUG")
    assert sum(getattr(h, "_maintenanceops", False) for h in logger.handlers) == 1
    assert logger.level == logging.DEBUG and logger.propagate is False
