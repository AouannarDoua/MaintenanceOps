"""params.yaml validation tests."""

from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from ml.config import load_params

VALID = {
    "seed": 42,
    "split": {"validation_size": 0.15, "test_size": 0.15, "d1_fraction_of_pool": 0.7},
    "features": {"engineered": True},
    "model": {
        "config_name": "C1",
        "architecture": "RandomForestClassifier",
        "n_estimators": 100,
        "max_depth": 5,
        "random_state": 42,
        "class_weight": "balanced",
    },
}


def write(tmp_path: Path, content: dict) -> Path:
    path = tmp_path / "params.yaml"
    path.write_text(yaml.safe_dump(content), encoding="utf-8")
    return path


# The documented configurations (docs/SCENARIOS.md): C2 changes ONLY max_depth.
KNOWN_CONFIGS = {"C1": {"max_depth": 5}, "C2": {"max_depth": 8}, "C3": {"max_depth": 1}}


def test_repository_params_are_a_documented_configuration() -> None:
    params = load_params()
    expected = KNOWN_CONFIGS[params.model.config_name]
    assert params.model.max_depth == expected["max_depth"]
    assert params.model.n_estimators == 100 and params.model.random_state == 42


def test_valid_params(tmp_path: Path) -> None:
    params = load_params(write(tmp_path, VALID))
    assert params.split.test_size == 0.15


@pytest.mark.parametrize(
    ("section", "key", "value"),
    [
        ("split", "validation_size", 0.0),
        ("split", "test_size", 0.7),
        ("split", "d1_fraction_of_pool", 1.0),
        ("model", "n_estimators", 0),
        ("model", "max_depth", -1),
        ("model", "architecture", "SVC"),
        ("model", "class_weight", "auto"),
    ],
)
def test_invalid_values_are_rejected(tmp_path: Path, section: str, key: str, value: object) -> None:
    content = {**VALID, section: {**VALID[section], key: value}}
    with pytest.raises(ValidationError):
        load_params(write(tmp_path, content))


def test_held_out_sets_must_leave_a_training_pool(tmp_path: Path) -> None:
    content = {**VALID, "split": {**VALID["split"], "validation_size": 0.3, "test_size": 0.3}}
    with pytest.raises(ValidationError, match="at least 40%"):
        load_params(write(tmp_path, content))


def test_unknown_keys_are_rejected(tmp_path: Path) -> None:
    content = {**VALID, "model": {**VALID["model"], "max_dept": 8}}  # typo must not pass silently
    with pytest.raises(ValidationError):
        load_params(write(tmp_path, content))
