"""FastAPI application factory.

Run locally:  uvicorn app.main:app --port 8000 --no-access-log
The model bundle is loaded ONCE at startup (lifespan). If it is missing or fails its
integrity checks the API still starts (liveness OK) but ``/ready`` answers 503 and model
routes answer 503 with the reason, so Kubernetes never routes traffic to it.
"""

import re
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from time import perf_counter

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from starlette.responses import Response

from app.api import health, model, predict, predictions, system
from app.config import Settings
from app.db import Database
from app.errors import install_error_handlers
from app.logs import configure_logging, get_logger
from app.metrics import AppMetrics
from app.model_service import ModelService

REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
QUIET_PATHS = frozenset({"/health", "/ready", "/metrics"})
LOGGER = get_logger("http")

DESCRIPTION = """
Predictive maintenance API (academic prototype, synthetic AI4I 2020 data).

* `risk_score` is a model score in [0, 1], **not a calibrated probability**.
* Every prediction is stored in the history with the model version that produced it.
* All errors share one envelope: `{"error", "message", "details", "request_id"}`.
"""


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    state = app.state
    state.model_service.load()
    state.database.init()
    metrics: AppMetrics = state.metrics
    bundle = state.model_service.bundle
    metrics.model_loaded.set(1 if bundle else 0)
    metrics.model_load_duration.set(state.model_service.load_duration_seconds or 0)
    settings = state.settings
    metrics.app_info.labels(settings.app_version, settings.app_git_sha or "unknown").set(1)
    metrics.initialise(bundle.model_version if bundle else None)
    if bundle is not None:
        metrics.model_info.labels(
            bundle.model_version,
            bundle.metadata["config"],
            bundle.artifact_sha256,
            bundle.metadata.get("mlflow_run_id") or "none",
            (bundle.metadata.get("git_commit") or "unknown")[:12],
        ).set(1)
    if state.database.init_error:
        LOGGER.error("database init failed: %s", state.database.init_error)
    yield
    state.database.engine.dispose()


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    configure_logging(settings.log_level)
    app = FastAPI(
        title="MaintenanceOps API",
        version=settings.app_version,
        description=DESCRIPTION,
        root_path=settings.app_root_path,
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.metrics = AppMetrics()
    app.state.model_service = ModelService(settings.model_dir)
    app.state.database = Database(settings.database_url)
    app.state.started_at = datetime.now(UTC)

    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_methods=["GET", "POST"],
            allow_headers=["Content-Type", "X-Request-ID"],
            expose_headers=["X-Request-ID"],
        )

    @app.middleware("http")
    async def observe(request: Request, call_next) -> Response:  # noqa: ANN001
        incoming = request.headers.get("x-request-id", "")
        request_id = incoming if REQUEST_ID.match(incoming) else uuid.uuid4().hex
        request.state.request_id = request_id
        start = perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
        finally:
            route = getattr(request.scope.get("route"), "path", None) or "unmatched"
            duration = perf_counter() - start
            metrics: AppMetrics = request.app.state.metrics
            metrics.http_requests.labels(request.method, route, str(status)).inc()
            metrics.http_duration.labels(request.method, route).observe(duration)
            LOGGER.log(
                10 if request.url.path in QUIET_PATHS else 20,
                "%s %s %s",
                request.method,
                request.url.path,
                status,
                extra={
                    "event": "http_request",
                    "request_id": request_id,
                    "method": request.method,
                    "path": request.url.path,
                    "status": status,
                    "duration_ms": round(duration * 1000, 2),
                },
            )
        response.headers["X-Request-ID"] = request_id
        return response

    install_error_handlers(app)
    for router in (health.router, predict.router, predictions.router, model.router, system.router):
        app.include_router(router)
    return app


app = create_app()
