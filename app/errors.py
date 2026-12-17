"""Uniform JSON error envelope: ``{"error", "message", "details", "request_id"}``."""

import math
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.logs import get_logger
from app.metrics import field_label
from app.model_service import ModelNotReadyError

LOGGER = get_logger("errors")
HTTP_ERROR_CODES = {
    400: "bad_request",
    404: "not_found",
    405: "method_not_allowed",
    413: "payload_too_large",
    415: "unsupported_media_type",
}
SCALARS = (str, int, float, bool, type(None))


def error_response(
    request: Request,
    status_code: int,
    error: str,
    message: str,
    details: list[dict[str, Any]] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    body = {
        "error": error,
        "message": message,
        "details": details,
        "request_id": getattr(request.state, "request_id", None),
    }
    return JSONResponse(status_code=status_code, content=body, headers=headers)


def validation_details(exc: RequestValidationError) -> list[dict[str, Any]]:
    details = []
    for err in exc.errors():
        loc = [str(p) for p in err.get("loc", ()) if p not in ("body", "query", "path")]
        received = err.get("input")
        if err.get("type") == "missing" or not isinstance(received, SCALARS):
            received = None
        elif isinstance(received, float) and not math.isfinite(received):
            received = str(received)  # NaN / inf are not valid JSON: echo them as text
        details.append(
            {"field": ".".join(loc) or "body", "issue": err.get("msg", ""), "received": received}
        )
    return details


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(RequestValidationError)
    async def _validation(request: Request, exc: RequestValidationError) -> JSONResponse:
        details = validation_details(exc)
        if request.url.path.endswith("/predict"):
            metrics = request.app.state.metrics
            metrics.invalid_predictions.inc()
            for field in sorted({field_label(d["field"]) for d in details}):
                metrics.invalid_prediction_fields.labels(field).inc()
        return error_response(
            request,
            422,
            "validation_error",
            "Invalid input. Fix the fields listed in 'details' and retry.",
            details,
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = HTTP_ERROR_CODES.get(exc.status_code, "http_error")
        return error_response(
            request, exc.status_code, code, str(exc.detail), headers=getattr(exc, "headers", None)
        )

    @app.exception_handler(ModelNotReadyError)
    async def _not_ready(request: Request, exc: ModelNotReadyError) -> JSONResponse:
        if request.url.path.endswith("/predict"):
            request.app.state.metrics.prediction_failures.labels("model_not_ready").inc()
        return error_response(
            request,
            503,
            "model_not_ready",
            "The model is not loaded. See GET /ready and GET /system/info for the reason.",
            headers={"Retry-After": "30"},
        )

    @app.exception_handler(Exception)
    async def _unexpected(request: Request, exc: Exception) -> JSONResponse:
        LOGGER.exception(
            "unhandled error",
            extra={"event": "unhandled_error", "request_id": request.state.request_id},
        )
        if request.url.path.endswith("/predict"):
            request.app.state.metrics.prediction_failures.labels("internal_error").inc()
        return error_response(
            request,
            500,
            "internal_error",
            "Unexpected server error. Report the request_id to the maintainers.",
        )
