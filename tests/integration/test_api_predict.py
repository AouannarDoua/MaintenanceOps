"""POST /predict: real scoring, input validation and storage."""

import json

import pytest

from tests.integration.conftest import VALID_INPUT

pytestmark = pytest.mark.integration


def test_predict_returns_a_scored_and_stored_prediction(client) -> None:
    response = client.post("/predict", json=VALID_INPUT)
    assert response.status_code == 200
    body = response.json()
    assert 0.0 <= body["risk_score"] <= 1.0
    assert body["prediction"] == int(body["risk_score"] >= body["decision_threshold"])
    assert body["label"] == ("failure_risk" if body["prediction"] else "normal")
    assert body["calibrated"] is False
    assert body["stored"] is True and body["id"] == 1
    assert body["created_at"].endswith("Z")
    band = body["score_band"]
    assert band["low"] <= body["risk_score"] <= band["high"]
    assert response.headers["X-Request-ID"]


def test_predict_is_deterministic(client) -> None:
    first = client.post("/predict", json=VALID_INPUT).json()
    second = client.post("/predict", json=VALID_INPUT).json()
    assert first["risk_score"] == second["risk_score"]
    assert second["id"] == first["id"] + 1


def test_model_version_is_identical_on_predict_and_model_card(client) -> None:
    predicted = client.post("/predict", json=VALID_INPUT).json()
    card = client.get("/model-card").json()
    assert predicted["model_version"] == card["model_version"]
    assert predicted["artifact_sha256"] == card["traceability"]["artifact_sha256"]


def test_integers_are_accepted_for_numeric_fields(client) -> None:
    payload = {**VALID_INPUT, "air_temperature": 300, "process_temperature": 310}
    assert client.post("/predict", json=payload).status_code == 200


def test_input_outside_training_range_is_flagged_not_rejected(client) -> None:
    response = client.post("/predict", json={**VALID_INPUT, "torque": 140.0})
    assert response.status_code == 200
    flagged = response.json()["out_of_range"]
    assert [item["field"] for item in flagged] == ["torque"]
    assert flagged[0]["value"] == 140.0 and flagged[0]["observed_max"] < 140.0
    metrics = client.get("/metrics").text
    assert 'prediction_out_of_range_inputs_total{field="torque"} 1.0' in metrics


@pytest.mark.parametrize(
    ("change", "field"),
    [
        ({"product_type": "X"}, "product_type"),
        ({"air_temperature": 200.0}, "air_temperature"),
        ({"rotational_speed": 0}, "rotational_speed"),
        ({"torque": -1}, "torque"),
        ({"tool_wear": 501}, "tool_wear"),
        ({"torque": "40"}, "torque"),
        ({"torque": True}, "torque"),
        ({"torque": None}, "torque"),
        ({"process_temperature": 299.9}, "process_temperature"),
        ({"unexpected": 1}, "unexpected"),
    ],
)
def test_invalid_inputs_are_rejected_with_details(client, change, field) -> None:
    response = client.post("/predict", json={**VALID_INPUT, **change})
    assert response.status_code == 422
    body = response.json()
    assert body["error"] == "validation_error"
    assert field in [d["field"] for d in body["details"]]
    assert body["request_id"] == response.headers["X-Request-ID"]


def test_missing_field_is_reported(client) -> None:
    payload = {k: v for k, v in VALID_INPUT.items() if k != "tool_wear"}
    details = client.post("/predict", json=payload).json()["details"]
    assert details == [{"field": "tool_wear", "issue": "Field required", "received": None}]


@pytest.mark.parametrize("token", ["NaN", "Infinity", "-Infinity"])
def test_non_finite_numbers_are_rejected(client, token) -> None:
    raw = json.dumps(VALID_INPUT).replace('"torque": 40.0', f'"torque": {token}')
    response = client.post("/predict", content=raw, headers={"Content-Type": "application/json"})
    assert response.status_code == 422
    detail = response.json()["details"][0]
    assert detail["field"] == "torque" and detail["received"] in ("nan", "inf", "-inf")


def test_malformed_json_is_a_validation_error(client) -> None:
    response = client.post(
        "/predict", content=b"{not json", headers={"Content-Type": "application/json"}
    )
    assert response.status_code == 422
    assert response.json()["error"] == "validation_error"


def test_invalid_requests_are_counted_and_not_stored(client) -> None:
    client.post("/predict", json={**VALID_INPUT, "product_type": "X"})
    client.post("/predict", json={**VALID_INPUT, "torque": -1, "tool_wear": 9999, "foo": 1})
    metrics = client.get("/metrics").text
    assert "invalid_predictions_total 2.0" in metrics
    assert 'invalid_prediction_fields_total{field="product_type"} 1.0' in metrics
    assert 'invalid_prediction_fields_total{field="torque"} 1.0' in metrics
    assert 'invalid_prediction_fields_total{field="tool_wear"} 1.0' in metrics
    assert 'invalid_prediction_fields_total{field="other"} 1.0' in metrics  # unknown field
    assert 'invalid_prediction_fields_total{field="rotational_speed"} 0.0' in metrics
    assert 'prediction_failures_total{reason="model_not_ready"} 0.0' in metrics
    assert client.get("/predictions").json()["total"] == 0


def test_prediction_is_returned_even_if_history_write_fails(client, monkeypatch) -> None:
    from sqlalchemy.orm import Session

    def broken_commit(self) -> None:
        raise RuntimeError("disk full")

    monkeypatch.setattr(Session, "commit", broken_commit)
    response = client.post("/predict", json=VALID_INPUT)
    assert response.status_code == 200
    assert response.json()["stored"] is False and response.json()["id"] is None
    monkeypatch.undo()
    assert "prediction_storage_failures_total 1.0" in client.get("/metrics").text
    assert client.get("/predictions").json()["total"] == 0
