"""Kubernetes probes and Prometheus endpoint (kept at the root path, outside ``/api``)."""

from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse, Response

from app.api.deps import get_metrics, get_model_service
from app.metrics import AppMetrics
from app.model_service import ModelService

router = APIRouter(tags=["operations"])


@router.get("/health", summary="Liveness: the process answers")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get(
    "/ready",
    summary="Readiness: a verified model is loaded",
    responses={503: {"description": "Model not loaded; 'reason' explains why"}},
)
def ready(service: Annotated[ModelService, Depends(get_model_service)]) -> JSONResponse:
    if service.bundle is None:
        return JSONResponse(
            status_code=503, content={"status": "not_ready", "reason": service.load_error}
        )
    return JSONResponse(content={"status": "ready", "model_version": service.bundle.model_version})


@router.get("/metrics", summary="Prometheus metrics (text exposition format)")
def metrics(registry: Annotated[AppMetrics, Depends(get_metrics)]) -> Response:
    return Response(content=registry.render(), media_type=registry.content_type)
