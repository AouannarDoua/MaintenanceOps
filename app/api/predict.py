"""``POST /predict``: score one machine state with the loaded model and store it."""

from time import perf_counter
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_metrics, get_model_service, get_session
from app.db import PredictionRecord, as_utc, utcnow_naive
from app.logs import get_logger
from app.metrics import AppMetrics
from app.model_service import ModelService
from app.schemas import ErrorResponse, PredictionInput, PredictionResponse

LOGGER = get_logger("predict")
router = APIRouter(tags=["prediction"])


@router.post(
    "/predict",
    response_model=PredictionResponse,
    summary="Predict the failure risk of one machine state",
    responses={
        422: {"model": ErrorResponse, "description": "Invalid input"},
        503: {"model": ErrorResponse, "description": "Model not loaded"},
    },
)
def predict(
    payload: PredictionInput,
    service: Annotated[ModelService, Depends(get_model_service)],
    metrics: Annotated[AppMetrics, Depends(get_metrics)],
    session: Annotated[Session, Depends(get_session)],
) -> PredictionResponse:
    bundle = service.require()
    row = payload.model_dump()
    start = perf_counter()
    scored = service.score(row)
    elapsed = perf_counter() - start
    created_at = utcnow_naive()

    metrics.inference_duration.observe(elapsed)
    metrics.predictions.labels(scored.label, bundle.model_version).inc()
    metrics.risk_score.observe(scored.risk_score)
    for item in scored.out_of_range:
        metrics.out_of_range_inputs.labels(item["field"]).inc()

    record = PredictionRecord(
        created_at=created_at,
        **row,
        risk_score=scored.risk_score,
        prediction=scored.prediction,
        label=scored.label,
        decision_threshold=bundle.decision_threshold,
        model_version=bundle.model_version,
        artifact_sha256=bundle.artifact_sha256,
        latency_ms=round(elapsed * 1000, 3),
        out_of_range=bool(scored.out_of_range),
    )
    record_id: int | None = None
    try:
        session.add(record)
        session.commit()
        record_id = record.id
    except Exception:
        # The prediction is still valid and returned; only the history write failed.
        session.rollback()
        metrics.storage_failures.inc()
        LOGGER.exception("prediction not stored", extra={"event": "history_write_failed"})

    return PredictionResponse(
        id=record_id,
        created_at=as_utc(created_at),
        prediction=scored.prediction,
        label=scored.label,
        risk_score=scored.risk_score,
        decision_threshold=bundle.decision_threshold,
        model_version=bundle.model_version,
        artifact_sha256=bundle.artifact_sha256,
        out_of_range=scored.out_of_range,
        score_band=scored.score_band,
        stored=record_id is not None,
    )
