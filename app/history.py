"""Queries on the prediction history: filtered pages, CSV export and dashboard statistics.

Every number returned here is computed from stored predictions; an empty history gives
zero counts and ``null`` ratios, never placeholder values.
"""

import csv
import io
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

import numpy as np
from sqlalchemy import Select, case, func, select
from sqlalchemy.orm import Session

from app.db import PredictionRecord, as_utc, to_utc_naive, utcnow_naive

EXPORT_COLUMNS = (
    "id",
    "created_at",
    "product_type",
    "air_temperature",
    "process_temperature",
    "rotational_speed",
    "torque",
    "tool_wear",
    "risk_score",
    "prediction",
    "label",
    "decision_threshold",
    "model_version",
    "artifact_sha256",
    "latency_ms",
    "out_of_range",
)


@dataclass(frozen=True)
class HistoryFilters:
    label: str | None = None
    product_type: str | None = None
    min_score: float | None = None
    max_score: float | None = None
    date_from: datetime | None = None
    date_to: datetime | None = None
    model_version: str | None = None

    def apply(self, query: Select) -> Select:
        r = PredictionRecord
        if self.label is not None:
            query = query.where(r.label == self.label)
        if self.product_type is not None:
            query = query.where(r.product_type == self.product_type)
        if self.min_score is not None:
            query = query.where(r.risk_score >= self.min_score)
        if self.max_score is not None:
            query = query.where(r.risk_score <= self.max_score)
        if self.date_from is not None:
            query = query.where(r.created_at >= to_utc_naive(self.date_from))
        if self.date_to is not None:
            query = query.where(r.created_at <= to_utc_naive(self.date_to))
        if self.model_version is not None:
            query = query.where(r.model_version == self.model_version)
        return query


def record_to_dict(record: PredictionRecord) -> dict[str, Any]:
    out = {name: getattr(record, name) for name in EXPORT_COLUMNS}
    out["created_at"] = as_utc(record.created_at)
    out["out_of_range"] = bool(record.out_of_range)
    return out


def page(
    session: Session, filters: HistoryFilters, limit: int, offset: int
) -> tuple[list[dict[str, Any]], int]:
    """Newest first."""
    total = session.scalar(filters.apply(select(func.count(PredictionRecord.id)))) or 0
    rows = session.scalars(
        filters.apply(select(PredictionRecord))
        .order_by(PredictionRecord.created_at.desc(), PredictionRecord.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return [record_to_dict(r) for r in rows], int(total)


def export_csv(session: Session, filters: HistoryFilters, max_rows: int) -> str:
    rows, _ = page(session, filters, limit=max_rows, offset=0)
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=EXPORT_COLUMNS, lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({**row, "created_at": row["created_at"].isoformat()})
    return buffer.getvalue()


def _ratio(part: int, whole: int) -> float | None:
    return part / whole if whole else None


def stats(session: Session, days: int, latency_window: int = 1000) -> dict[str, Any]:
    """Aggregates for the dashboard over the whole history plus a daily series."""
    r = PredictionRecord
    is_risk = func.sum(case((r.prediction == 1, 1), else_=0))
    total, risks, mean_score, out_of_range, first, last = session.execute(
        select(
            func.count(r.id),
            is_risk,
            func.avg(r.risk_score),
            func.sum(case((r.out_of_range.is_(True), 1), else_=0)),
            func.min(r.created_at),
            func.max(r.created_at),
        )
    ).one()
    total, risks, out_of_range = int(total or 0), int(risks or 0), int(out_of_range or 0)

    by_type = {
        p: {"total": int(n), "failure_risk": int(k or 0)}
        for p, n, k in session.execute(
            select(r.product_type, func.count(r.id), is_risk).group_by(r.product_type)
        )
    }
    by_version = [
        {"model_version": v, "total": int(n)}
        for v, n in session.execute(
            select(r.model_version, func.count(r.id))
            .group_by(r.model_version)
            .order_by(func.count(r.id).desc())
        )
    ]

    today = utcnow_naive().date()
    start = today - timedelta(days=days - 1)
    day = func.date(r.created_at)
    counts = {
        str(d): (int(n), int(k or 0))
        for d, n, k in session.execute(
            select(day, func.count(r.id), is_risk)
            .where(r.created_at >= datetime.combine(start, datetime.min.time()))
            .group_by(day)
        )
    }
    daily = []
    for i in range(days):
        current: date = start + timedelta(days=i)
        n, k = counts.get(current.isoformat(), (0, 0))
        daily.append({"date": current.isoformat(), "total": n, "failure_risk": k})

    latencies = session.scalars(
        select(r.latency_ms).order_by(r.created_at.desc()).limit(latency_window)
    ).all()
    latency = None
    if latencies:
        values = np.asarray(latencies, dtype=float)
        latency = {
            "window": len(values),
            "p50_ms": float(np.percentile(values, 50)),
            "p95_ms": float(np.percentile(values, 95)),
        }

    return {
        "total": total,
        "failure_risk": risks,
        "failure_risk_share": _ratio(risks, total),
        "mean_risk_score": float(mean_score) if mean_score is not None else None,
        "out_of_range": out_of_range,
        "first_at": as_utc(first) if first else None,
        "last_at": as_utc(last) if last else None,
        "by_product_type": by_type,
        "by_model_version": by_version,
        "days": days,
        "daily": daily,
        "latency": latency,
    }
