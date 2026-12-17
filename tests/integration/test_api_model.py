"""Model routes: Model Card, input schema, performance, and bundle integrity."""

import json

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from ml.features import FEATURE_BOUNDS, NUMERIC_FEATURES
from ml.io_utils import read_json
from tests.integration.conftest import VALID_INPUT, make_settings

pytestmark = pytest.mark.integration


def test_model_card_describes_the_loaded_bundle(client, bundle_dir) -> None:
    card = client.get("/model-card").json()
    metadata = read_json(bundle_dir / "metadata.json")
    evaluation = read_json(bundle_dir / "evaluation.json")
    assert card["architecture"] == metadata["architecture"] == "RandomForestClassifier"
    assert card["model_version_source"] == "artifact_sha256"
    assert card["model_version"] == f"{metadata['config']}-{metadata['artifact_sha256'][:12]}"
    assert card["score_is_calibrated"] is False
    assert card["traceability"]["artifact_sha256"] == metadata["artifact_sha256"]
    assert card["traceability"]["validation_set_sha256"] == evaluation["validation_set_sha256"]
    assert card["validation_metrics"]["f1_macro"] == evaluation["metrics"]["f1_macro"]
    assert card["promotion_policy"]["status"] == "frozen"
    joined = " ".join(card["limitations"])
    assert "NOT a calibrated probability" in joined and "test set" in joined


def test_input_schema_uses_bounds_and_training_profile(client, bundle_dir) -> None:
    schema = client.get("/model/input-schema").json()
    profile = read_json(bundle_dir / "input_profile.json")
    assert [f["name"] for f in schema["numeric"]] == list(NUMERIC_FEATURES)
    for field in schema["numeric"]:
        assert (field["min"], field["max"]) == FEATURE_BOUNDS[field["name"]]
        assert field["observed"] == profile["numeric"][field["name"]]
    assert [o["value"] for o in schema["product_type"]["options"]] == ["L", "M", "H"]
    reference = schema["reference_input"]
    assert client.post("/predict", json=reference).status_code == 200


def test_performance_serves_the_evaluation_of_this_artifact(client, bundle_dir) -> None:
    perf = client.get("/model/performance").json()
    evaluation = read_json(bundle_dir / "evaluation.json")
    assert perf["test_set_used"] is False
    assert perf["artifact_sha256"] == evaluation["artifact_sha256"]
    assert perf["metrics"]["confusion_matrix"] == evaluation["metrics"]["confusion_matrix"]
    assert perf["curves"] == evaluation["curves"]
    assert perf["score_bands"] == evaluation["score_bands"]
    # The synthetic bundle has no phase 3 / 4 selection reports: reported as absent.
    assert perf["comparison"] is None and perf["study"] is None


def test_model_card_lists_missed_failures_when_study_is_present(bundle_copy) -> None:
    selection = {
        "test_set_used": False,
        "study": {"false_negatives_by_mode": {"RF (artifact)": {"TWF": 3}, "XGB": {"TWF": 1}}},
    }
    _rewrite(bundle_copy, "selection.json", selection)
    with TestClient(create_app(make_settings(bundle_copy))) as client:
        limitations = " ".join(client.get("/model-card").json()["limitations"])
    assert "TWF: 3" in limitations and "TWF: 1" not in limitations


def _rewrite(bundle, name: str, payload: dict) -> None:
    """Change a bundle file AND its manifest entry (a legitimately rebuilt bundle)."""
    from ml.metadata import sha256_file

    (bundle / name).write_text(json.dumps(payload), encoding="utf-8")
    manifest = read_json(bundle / "manifest.json")
    manifest["files"][name]["sha256"] = sha256_file(bundle / name)
    (bundle / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")


@pytest.mark.parametrize(
    ("damage", "reason"),
    [
        ("missing_manifest", "manifest.json not found"),
        ("missing_file", "bundle file missing: selection.json"),
        ("tampered_model", "integrity check failed for model.joblib"),
        ("foreign_evaluation", "evaluation.json was produced for another artifact"),
        ("foreign_metadata", "metadata.json does not describe model.joblib"),
        ("wrong_features", "input features differ"),
    ],
)
def test_damaged_bundle_is_never_served(bundle_copy, damage, reason) -> None:
    if damage == "missing_manifest":
        (bundle_copy / "manifest.json").unlink()
    elif damage == "missing_file":
        (bundle_copy / "selection.json").unlink()
    elif damage == "tampered_model":
        with (bundle_copy / "model.joblib").open("ab") as handle:
            handle.write(b"x")
    elif damage == "foreign_evaluation":
        evaluation = read_json(bundle_copy / "evaluation.json")
        _rewrite(bundle_copy, "evaluation.json", {**evaluation, "artifact_sha256": "0" * 64})
    elif damage == "foreign_metadata":
        metadata = read_json(bundle_copy / "metadata.json")
        _rewrite(bundle_copy, "metadata.json", {**metadata, "artifact_sha256": "0" * 64})
    else:
        metadata = read_json(bundle_copy / "metadata.json")
        _rewrite(bundle_copy, "metadata.json", {**metadata, "input_features": ["torque"]})

    with TestClient(create_app(make_settings(bundle_copy))) as client:
        assert client.get("/health").status_code == 200
        ready = client.get("/ready")
        assert ready.status_code == 503 and reason in ready.json()["reason"]
        for method, path in [
            ("post", "/predict"),
            ("get", "/model-card"),
            ("get", "/model/input-schema"),
            ("get", "/model/performance"),
        ]:
            kwargs = {"json": VALID_INPUT} if method == "post" else {}
            response = getattr(client, method)(path, **kwargs)
            assert response.status_code == 503
            assert response.json()["error"] == "model_not_ready"
            assert response.headers["Retry-After"] == "30"
        metrics = client.get("/metrics").text
        assert "model_loaded 0.0" in metrics
        assert 'prediction_failures_total{reason="model_not_ready"} 1.0' in metrics
        info = client.get("/system/info").json()["model"]
        assert info["ready"] is False and reason in info["load_error"]


def test_registry_version_is_used_once_promoted(bundle_copy) -> None:
    metadata = read_json(bundle_copy / "metadata.json")
    _rewrite(bundle_copy, "metadata.json", {**metadata, "model_version": "3"})
    with TestClient(create_app(make_settings(bundle_copy))) as client:
        assert client.post("/predict", json=VALID_INPUT).json()["model_version"] == "3"
        card = client.get("/model-card").json()
        assert card["model_version"] == "3" and card["model_version_source"] == "registry"
