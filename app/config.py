"""Runtime configuration, read from environment variables (12-factor).

Every value has a safe local default so that ``uvicorn app.main:app`` works out of the box;
Docker / Kubernetes override them with environment variables (see ``.env.example`` and
``docs/DEVOPS_HANDOFF.md``). No secret has a default here.
"""

from functools import cached_property
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """API settings. Field ``foo_bar`` is read from the environment variable ``FOO_BAR``."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        protected_namespaces=(),
    )

    app_env: Literal["development", "test", "staging", "production"] = "development"
    app_version: str = "0.1.0"
    # Git commit of the running build, injected at image build time by CI (optional).
    app_git_sha: str | None = None
    # Path prefix added by a reverse proxy (e.g. "/api"); only affects /docs and OpenAPI.
    app_root_path: str = ""
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    # Directory produced by ``python -m ml.package`` (model + metadata + evaluation reports).
    model_dir: Path = Path("bundle")
    # SQLAlchemy URL of the prediction history. SQLite by default; PostgreSQL in the cloud
    # (``postgresql+psycopg://...``, credentials from a Kubernetes Secret).
    database_url: str = "sqlite:///./var/maintenanceops.db"

    # Comma-separated allowed origins. Empty = CORS disabled (frontend and API share the
    # same origin behind the Vite proxy locally and the ingress in the cloud).
    cors_allowed_origins: str = ""

    history_max_page_size: int = Field(default=200, ge=1, le=1000)
    export_max_rows: int = Field(default=10_000, ge=1)

    @cached_property
    def cors_origins(self) -> list[str]:
        """Parsed list of CORS origins."""
        return [o.strip() for o in self.cors_allowed_origins.split(",") if o.strip()]
