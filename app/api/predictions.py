"""Prediction history: filtered pages, CSV export and dashboard statistics."""

from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from fastapi.exceptions import RequestValidationError
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app import history
from app.api.deps import get_session, get_settings
from app.config import Settings
from app.db import to_utc_naive
from app.history import HistoryFilters
from app.schemas import Label, PredictionPage, ProductType

router = APIRouter(prefix="/predictions", tags=["history"])


def _invalid(field: str, message: str, value: Any) -> RequestValidationError:
    return RequestValidationError(
        [{"loc": ("query", field), "msg": message, "type": "value_error", "input": value}]
    )


def history_filters(
    label: Annotated[Label | None, Query()] = None,
    product_type: Annotated[ProductType | None, Query()] = None,
    min_score: Annotated[float | None, Query(ge=0, le=1)] = None,
    max_score: Annotated[float | None, Query(ge=0, le=1)] = None,
    date_from: Annotated[datetime | None, Query(description="ISO 8601; naive = UTC")] = None,
    date_to: Annotated[datetime | None, Query(description="ISO 8601; naive = UTC")] = None,
    model_version: Annotated[str | None, Query(max_length=64)] = None,
) -> HistoryFilters:
    if min_score is not None and max_score is not None and min_score > max_score:
        raise _invalid("min_score", "must be less than or equal to max_score", min_score)
    if date_from and date_to and to_utc_naive(date_from) > to_utc_naive(date_to):
        raise _invalid("date_from", "must be earlier than or equal to date_to", str(date_from))
    return HistoryFilters(
        label, product_type, min_score, max_score, date_from, date_to, model_version
    )


@router.get("", response_model=PredictionPage, summary="Stored predictions, newest first")
def list_predictions(
    filters: Annotated[HistoryFilters, Depends(history_filters)],
    session: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    limit: Annotated[int, Query(ge=1)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict[str, Any]:
    limit = min(limit, settings.history_max_page_size)
    items, total = history.page(session, filters, limit, offset)
    return {"items": items, "total": total, "limit": limit, "offset": offset}


@router.get(
    "/export",
    summary="Stored predictions as CSV (same filters)",
    response_class=Response,
    responses={200: {"content": {"text/csv": {}}}},
)
def export_predictions(
    filters: Annotated[HistoryFilters, Depends(history_filters)],
    session: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> Response:
    body = history.export_csv(session, filters, settings.export_max_rows)
    return Response(
        content=body,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="predictions.csv"'},
    )


@router.get("/stats", summary="Aggregates of the stored predictions (dashboard)")
def prediction_stats(
    session: Annotated[Session, Depends(get_session)],
    days: Annotated[int, Query(ge=1, le=365)] = 30,
) -> dict[str, Any]:
    return history.stats(session, days)
