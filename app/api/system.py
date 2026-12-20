"""``GET /system/info``: technical state of the running service (no secrets, no paths)."""

import os
import platform
import sys
from datetime import UTC, datetime
from importlib import metadata as importlib_metadata
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from sqlalchemy import func, select

from app.api.deps import get_database, get_model_service, get_settings
from app.config import Settings
from app.db import Database, PredictionRecord
from app.model_service import ModelService

router = APIRouter(tags=["operations"])
LIBRARIES = (
    "fastapi",
    "uvicorn",
    "pydantic",
    "scikit-learn",
    "numpy",
    "pandas",
    "sqlalchemy",
    "prometheus-client",
)
THREAD_VARIABLES = ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS")


def _version(name: str) -> str | None:
    try:
        return importlib_metadata.version(name)
    except importlib_metadata.PackageNotFoundError:
        return None


def process_rss_mb() -> float | None:
    """Current resident memory on Linux (containers); ``None`` where /proc is unavailable."""
    status = Path("/proc/self/status")
    if not status.is_file():
        return None
    for line in status.read_text().splitlines():
        if line.startswith("VmRSS:"):
            return round(int(line.split()[1]) / 1024, 1)
    return None  # pragma: no cover


def _stored_predictions(database: Database) -> int | None:
    try:
        with database.engine.connect() as connection:
            return int(connection.execute(select(func.count(PredictionRecord.id))).scalar_one())
    except Exception:
        return None


@router.get("/system/info", summary="Service, model, database and runtime state")
def system_info(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    service: Annotated[ModelService, Depends(get_model_service)],
    database: Annotated[Database, Depends(get_database)],
) -> dict[str, Any]:
    started_at: datetime = request.app.state.started_at
    now = datetime.now(UTC)
    bundle = service.bundle
    reachable = database.ping()
    return {
        "checked_at": now,
        "app": {
            "name": "maintenanceops-api",
            "version": settings.app_version,
            "environment": settings.app_env,
            "git_sha": settings.app_git_sha,
            "started_at": started_at,
            "uptime_seconds": round((now - started_at).total_seconds(), 1),
        },
        "model": {
            "ready": bundle is not None,
            "load_error": service.load_error,
            "load_duration_seconds": service.load_duration_seconds,
            "loaded_at": bundle.loaded_at if bundle else None,
            "model_version": bundle.model_version if bundle else None,
            "artifact_sha256": bundle.artifact_sha256 if bundle else None,
            "bundle_dir": settings.model_dir.name,
        },
        "database": {
            "backend": database.backend,
            "reachable": reachable,
            "init_error": database.init_error,
            "predictions_stored": _stored_predictions(database) if reachable else None,
        },
        "runtime": {
            "python": platform.python_version(),
            "implementation": sys.implementation.name,
            "os": platform.system(),
            "machine": platform.machine(),
            "cpu_count": os.cpu_count(),
            "pid": os.getpid(),
            "process_rss_mb": process_rss_mb(),
            "thread_env": {name: os.environ.get(name) for name in THREAD_VARIABLES},
            "libraries": {name: _version(name) for name in LIBRARIES},
        },
    }
