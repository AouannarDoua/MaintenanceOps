"""Shared FastAPI dependencies (everything lives on ``app.state``, built in ``create_app``)."""

from collections.abc import Iterator

from fastapi import Request
from sqlalchemy.orm import Session

from app.config import Settings
from app.db import Database
from app.metrics import AppMetrics
from app.model_service import ModelService


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_model_service(request: Request) -> ModelService:
    return request.app.state.model_service


def get_metrics(request: Request) -> AppMetrics:
    return request.app.state.metrics


def get_database(request: Request) -> Database:
    return request.app.state.database


def get_session(request: Request) -> Iterator[Session]:
    yield from request.app.state.database.session()
