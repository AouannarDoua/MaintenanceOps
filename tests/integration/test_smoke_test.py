"""The smoke-test script against a REAL uvicorn server (synthetic bundle, temporary SQLite)."""

import json
import socket
import threading
import time
from collections.abc import Iterator
from pathlib import Path

import pytest
import uvicorn

from app.main import create_app
from scripts import smoke_test
from tests.integration.conftest import make_settings


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _serve(model_dir: Path, db: Path) -> Iterator[str]:
    app = create_app(make_settings(model_dir, database_url=f"sqlite:///{db.as_posix()}"))
    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 20
    while not server.started:
        if time.monotonic() > deadline:
            raise RuntimeError("uvicorn did not start")
        time.sleep(0.05)
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        thread.join(timeout=10)


@pytest.fixture
def live_api(bundle_dir: Path, tmp_path: Path) -> Iterator[str]:
    yield from _serve(bundle_dir, tmp_path / "history.db")


def test_smoke_test_passes_on_a_healthy_api(live_api, capsys, bundle_dir):
    sha = json.loads((bundle_dir / "metadata.json").read_text())["artifact_sha256"]
    code = smoke_test.main(["--api-url", live_api, "--check-metrics", "--expect-sha256", sha])
    report = json.loads(capsys.readouterr().out)
    assert code == 0, [c for c in report["checks"] if not c["ok"]]
    assert report["ok"] is True
    names = {c["name"] for c in report["checks"]}
    assert {"valid prediction", "prediction stored in history", "expected artifact served"} <= names


def test_smoke_test_fails_on_wrong_expected_version(live_api, capsys):
    code = smoke_test.main(
        ["--api-url", live_api, "--skip-predict", "--expect-model-version", "C9-x"]
    )
    report = json.loads(capsys.readouterr().out)
    assert code == 1
    failed = [c for c in report["checks"] if not c["ok"]]
    assert [c["name"] for c in failed] == ["expected model version served"]
    assert not any(c["name"] == "valid prediction" for c in report["checks"])


def test_smoke_test_fails_when_model_not_ready(tmp_path, capsys):
    empty = tmp_path / "empty_bundle"
    empty.mkdir()
    gen = _serve(empty, tmp_path / "h.db")
    url = next(gen)
    try:
        code = smoke_test.main(["--api-url", url, "--ready-timeout", "0"])
    finally:
        gen.close()
    report = json.loads(capsys.readouterr().out)
    assert code == 1
    assert report["checks"][-1]["name"] == "GET /ready (model loaded)"
    assert report["checks"][-1]["ok"] is False


def test_smoke_test_reports_unreachable_api(capsys):
    port = _free_port()
    code = smoke_test.main(["--api-url", f"http://127.0.0.1:{port}", "--ready-timeout", "0"])
    report = json.loads(capsys.readouterr().out)
    assert code == 1
    assert report["checks"] == [
        {"name": "GET /health", "ok": False, "detail": report["checks"][0]["detail"]}
    ]
    assert "unreachable" in report["checks"][0]["detail"]


def test_smoke_test_requires_a_target():
    with pytest.raises(SystemExit):
        smoke_test.main([])
