"""Probes, Prometheus metrics, system info, errors, request ids, CORS and persistence."""

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from tests.integration.conftest import VALID_INPUT, make_settings

pytestmark = pytest.mark.integration


def test_health_and_ready(client) -> None:
    assert client.get("/health").json() == {"status": "ok"}
    ready = client.get("/ready")
    assert ready.status_code == 200 and ready.json()["status"] == "ready"


def test_metrics_exposition(client) -> None:
    client.post("/predict", json=VALID_INPUT)
    client.get("/predictions/stats")
    client.get("/does-not-exist")
    response = client.get("/metrics")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    text = response.text
    assert "model_loaded 1.0" in text
    assert 'http_requests_total{method="POST",route="/predict",status="200"} 1.0' in text
    assert 'route="/predictions/stats"' in text
    assert 'route="unmatched",status="404"' in text
    assert "predictions_total{" in text and "prediction_risk_score_count 1.0" in text
    assert "model_inference_duration_seconds_count 1.0" in text
    assert 'model_info{artifact_sha256="' in text
    assert 'mlflow_run_id="none"' in text  # synthetic bundle: not a registered release
    assert 'app_info{git_sha="unknown",version="' in text
    # Bounded series exist at 0 before anything happens (rate() works from start).
    assert 'predictions_total{label="failure_risk",model_version="' in text


def test_system_info_reports_real_state(client) -> None:
    client.post("/predict", json=VALID_INPUT)
    info = client.get("/system/info").json()
    assert info["app"]["environment"] == "test" and info["app"]["uptime_seconds"] >= 0
    assert info["model"]["ready"] is True and info["model"]["load_duration_seconds"] > 0
    assert info["database"] == {
        "backend": "sqlite",
        "reachable": True,
        "init_error": None,
        "predictions_stored": 1,
    }
    assert info["runtime"]["libraries"]["scikit-learn"]
    assert "OMP_NUM_THREADS" in info["runtime"]["thread_env"]


def test_unreachable_database_is_reported(bundle_dir, tmp_path) -> None:
    settings = make_settings(bundle_dir, database_url="sqlite:///" + str(tmp_path / "h.db"))
    with TestClient(create_app(settings)) as client:
        client.app.state.database.engine.dispose()
        client.app.state.database.ping = lambda: False
        db = client.get("/system/info").json()["database"]
    assert db["reachable"] is False and db["predictions_stored"] is None


def test_error_envelope_for_404_and_405(client) -> None:
    missing = client.get("/nope")
    assert missing.status_code == 404
    assert missing.json() == {
        "error": "not_found",
        "message": "Not Found",
        "details": None,
        "request_id": missing.headers["X-Request-ID"],
    }
    wrong_method = client.get("/predict")
    assert wrong_method.status_code == 405 and wrong_method.json()["error"] == "method_not_allowed"


def test_unexpected_error_returns_500_envelope(bundle_dir) -> None:
    app = create_app(make_settings(bundle_dir))

    def boom() -> None:
        raise RuntimeError("secret internal detail")

    app.add_api_route("/boom", boom)
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/boom", headers={"X-Request-ID": "trace-123"})
        metrics = client.get("/metrics").text
    assert response.status_code == 500
    body = response.json()
    assert body["error"] == "internal_error" and body["request_id"] == "trace-123"
    assert "secret" not in response.text
    assert 'route="/boom",status="500"' in metrics
    assert 'prediction_failures_total{reason="internal_error"} 0.0' in metrics  # not /predict


def test_unexpected_prediction_error_is_counted(bundle_dir, monkeypatch) -> None:
    from app.model_service import ModelService

    def broken(self, row):  # noqa: ANN001
        raise RuntimeError("model exploded")

    monkeypatch.setattr(ModelService, "score", broken)
    with TestClient(create_app(make_settings(bundle_dir)), raise_server_exceptions=False) as c:
        assert c.post("/predict", json=VALID_INPUT).status_code == 500
        metrics = c.get("/metrics").text
    assert 'prediction_failures_total{reason="internal_error"} 1.0' in metrics


def test_request_id_is_propagated_or_generated(client) -> None:
    assert client.get("/health", headers={"X-Request-ID": "abc-1"}).headers["X-Request-ID"] == (
        "abc-1"
    )
    generated = client.get("/health", headers={"X-Request-ID": "bad id\nwith newline"})
    assert len(generated.headers["X-Request-ID"]) == 32


def test_cors_disabled_by_default_and_enabled_by_setting(bundle_dir, client) -> None:
    origin = {"Origin": "http://frontend.test"}
    assert "access-control-allow-origin" not in client.get("/health", headers=origin).headers
    settings = make_settings(bundle_dir, cors_allowed_origins="http://frontend.test, ")
    with TestClient(create_app(settings)) as cors_client:
        headers = cors_client.get("/health", headers=origin).headers
    assert headers["access-control-allow-origin"] == "http://frontend.test"


def test_history_survives_a_restart_with_a_file_database(bundle_dir, tmp_path) -> None:
    url = "sqlite:///" + (tmp_path / "nested" / "history.db").as_posix()
    with TestClient(create_app(make_settings(bundle_dir, database_url=url))) as client:
        stored = client.post("/predict", json=VALID_INPUT).json()
    with TestClient(create_app(make_settings(bundle_dir, database_url=url))) as client:
        items = client.get("/predictions").json()["items"]
    assert [item["id"] for item in items] == [stored["id"]]
    assert items[0]["risk_score"] == stored["risk_score"]


def test_openapi_documents_the_contract(client) -> None:
    schema = client.get("/openapi.json").json()
    paths = set(schema["paths"])
    assert {
        "/health",
        "/ready",
        "/predict",
        "/predictions",
        "/predictions/export",
        "/predictions/stats",
        "/model-card",
        "/model/input-schema",
        "/model/performance",
        "/system/info",
        "/metrics",
    } <= paths
    assert client.get("/docs").status_code == 200
