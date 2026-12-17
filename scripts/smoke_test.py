"""End-to-end smoke test of a running MaintenanceOps stack (standard library only).

It talks to the stack exactly like a browser does: through the frontend origin and its
``/api`` prefix (or directly to the API with ``--api-url``). It is used:

- locally, to check the frontend <-> backend integration (phase 9);
- by the CD pipeline after a deployment (docs/DEVOPS_HANDOFF.md §12), with
  ``--expect-model-version`` / ``--expect-sha256`` to prove the expected model is served.

Exit code 0 when every check passes, 1 otherwise. A JSON report is printed on stdout.

Note: the prediction check stores ONE prediction in the history (it is a real call).
Use ``--skip-predict`` where that is not wanted.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass, field
from email.message import Message
from typing import Any

VALID_INPUT = {
    "product_type": "M",
    "air_temperature": 300.0,
    "process_temperature": 310.0,
    "rotational_speed": 1500,
    "torque": 40.0,
    "tool_wear": 100,
}
INVALID_INPUT = {**VALID_INPUT, "process_temperature": 290.0, "tool_wear": 9999}
USER_AGENT = "maintenanceops-smoke-test/1"


@dataclass
class Check:
    name: str
    ok: bool
    detail: str = ""


@dataclass
class Report:
    frontend_url: str | None
    api_url: str
    checks: list[Check] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return all(c.ok for c in self.checks)

    def add(self, name: str, ok: bool, detail: str = "") -> bool:
        self.checks.append(Check(name, ok, detail))
        return ok


def http(
    method: str, url: str, body: Any = None, timeout: float = 10.0
) -> tuple[int, Message, bytes]:
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(url, data=data, method=method)
    request.add_header("User-Agent", USER_AGENT)
    request.add_header("Accept", "application/json, text/html;q=0.9, */*;q=0.1")
    if data is not None:
        request.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310
            return response.status, response.headers, response.read()
    except urllib.error.HTTPError as error:
        return error.code, error.headers, error.read()


def as_json(raw: bytes) -> Any:
    try:
        return json.loads(raw)
    except ValueError:
        return None


def wait_ready(api: str, timeout: float) -> tuple[bool, str]:
    deadline = time.monotonic() + timeout
    last = "no answer"
    while True:
        try:
            status, _, raw = http("GET", f"{api}/ready", timeout=5)
            payload = as_json(raw) or {}
            last = f"{status} {payload.get('status')}"
            if status == 200 and payload.get("status") == "ready":
                return True, payload.get("model_version", "")
        except (urllib.error.URLError, OSError) as error:
            last = f"unreachable ({error})"
        if time.monotonic() >= deadline:
            return False, last
        time.sleep(2)


def run(args: argparse.Namespace) -> Report:
    frontend = args.frontend_url.rstrip("/") if args.frontend_url else None
    api = (args.api_url or f"{frontend}{args.api_prefix}").rstrip("/")
    report = Report(frontend, api)

    if frontend:
        status, headers, raw = http("GET", f"{frontend}/")
        html = raw.decode(errors="replace")
        report.add(
            "frontend index served",
            status == 200 and "text/html" in headers.get("Content-Type", "") and "<div id=" in html,
            f"HTTP {status}",
        )
        status, _, raw = http("GET", f"{frontend}/history?label=normal")
        report.add(
            "SPA fallback on a client route",
            status == 200 and b"<div id=" in raw,
            f"HTTP {status}",
        )

    try:
        status, _, raw = http("GET", f"{api}/health")
    except (urllib.error.URLError, OSError) as error:
        report.add("GET /health", False, f"unreachable ({error})")
        return report
    report.add(
        "GET /health",
        status == 200 and (as_json(raw) or {}).get("status") == "ok",
        f"HTTP {status}",
    )

    ready, version = wait_ready(api, args.ready_timeout)
    if not report.add("GET /ready (model loaded)", ready, version):
        return report

    status, _, raw = http("GET", f"{api}/model-card")
    card = as_json(raw) or {}
    report.add(
        "GET /model-card matches /ready",
        status == 200 and card.get("model_version") == version,
        f"model_version={card.get('model_version')}",
    )
    sha = card.get("traceability", {}).get("artifact_sha256")
    if args.expect_model_version:
        report.add(
            "expected model version served",
            version == args.expect_model_version,
            f"served {version}, expected {args.expect_model_version}",
        )
    if args.expect_sha256:
        report.add(
            "expected artifact served",
            sha == args.expect_sha256,
            f"served {sha}, expected {args.expect_sha256}",
        )

    status, _, raw = http("GET", f"{api}/model/input-schema")
    schema = as_json(raw) or {}
    report.add(
        "GET /model/input-schema",
        status == 200 and len(schema.get("numeric", [])) == 5,
        f"HTTP {status}",
    )

    status, _, raw = http("POST", f"{api}/predict", INVALID_INPUT)
    error = as_json(raw) or {}
    fields = sorted(d.get("field") for d in error.get("details") or [])
    report.add(
        "invalid input rejected (422 envelope)",
        status == 422
        and error.get("error") == "validation_error"
        and bool(error.get("request_id")),
        f"HTTP {status}, fields={fields}",
    )

    if not args.skip_predict:
        started = time.perf_counter()
        status, _, raw = http("POST", f"{api}/predict", VALID_INPUT)
        latency_ms = (time.perf_counter() - started) * 1000
        result = as_json(raw) or {}
        score = result.get("risk_score")
        threshold = result.get("decision_threshold")
        consistent = (
            isinstance(score, float)
            and 0.0 <= score <= 1.0
            and result.get("calibrated") is False
            and result.get("prediction") == int(score >= threshold)
            and result.get("model_version") == version
        )
        report.add(
            "valid prediction",
            status == 200 and consistent,
            f"HTTP {status}, risk_score={score}, label={result.get('label')}, "
            f"client latency {latency_ms:.0f} ms",
        )
        if result.get("stored"):
            status, _, raw = http("GET", f"{api}/predictions?limit=5")
            ids = [item.get("id") for item in (as_json(raw) or {}).get("items", [])]
            report.add(
                "prediction stored in history", result.get("id") in ids, f"id={result.get('id')}"
            )
        else:
            report.add("prediction stored in history", False, "stored=false (database problem)")

    status, headers, raw = http("GET", f"{api}/predictions/export?label=failure_risk")
    report.add(
        "CSV export",
        status == 200
        and headers.get("Content-Type", "").startswith("text/csv")
        and raw.startswith(b"id,"),
        f"HTTP {status}",
    )
    status, _, raw = http("GET", f"{api}/model/performance")
    report.add(
        "GET /model/performance (test set unused)",
        status == 200 and (as_json(raw) or {}).get("test_set_used") is False,
        f"HTTP {status}",
    )
    if args.check_metrics:
        status, _, raw = http("GET", f"{api}/metrics")
        text = raw.decode(errors="replace")
        report.add(
            "GET /metrics exposes model and prediction metrics",
            status == 200 and "model_loaded 1.0" in text and "predictions_total" in text,
            f"HTTP {status}",
        )
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--frontend-url", help="Frontend origin, e.g. http://localhost:4173")
    parser.add_argument(
        "--api-prefix", default="/api", help="API prefix behind the frontend (default /api)"
    )
    parser.add_argument(
        "--api-url", help="Call the API directly instead (e.g. http://localhost:8000)"
    )
    parser.add_argument("--expect-model-version")
    parser.add_argument("--expect-sha256")
    parser.add_argument(
        "--ready-timeout", type=float, default=60.0, help="Seconds to wait for /ready"
    )
    parser.add_argument(
        "--skip-predict", action="store_true", help="Do not store a smoke prediction"
    )
    parser.add_argument("--check-metrics", action="store_true", help="Also check /metrics")
    args = parser.parse_args(argv)
    if not args.frontend_url and not args.api_url:
        parser.error("give --frontend-url and/or --api-url")
    report = run(args)
    print(json.dumps({"ok": report.ok, **asdict(report)}, indent=2))
    return 0 if report.ok else 1


if __name__ == "__main__":
    sys.exit(main())
