"""Load the model bundle once, verify it, and serve scores.

The bundle (``python -m ml.package``) is the only source of truth for what is served:
``/predict``, ``/model-card``, ``/model/performance`` and ``/metrics`` all read the SAME
in-memory ``LoadedBundle``, so the model version they report is consistent by construction.

Integrity: every file is checked against ``manifest.json`` (SHA-256) before the model is
unpickled, and the evaluation report must describe this exact artifact. A bundle that fails
any check is never served: the API stays up but ``/ready`` answers 503 with the reason.
"""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from typing import Any

import joblib
import numpy as np
import pandas as pd

from app.logs import get_logger
from ml.features import FEATURES, NUMERIC_FEATURES, TARGET_LABELS
from ml.io_utils import read_json
from ml.metadata import sha256_file

LOGGER = get_logger("model")
REQUIRED_FILES = (
    "model.joblib",
    "metadata.json",
    "evaluation.json",
    "selection.json",
    "input_profile.json",
    "promotion_policy.json",
)


class ModelNotReadyError(RuntimeError):
    """Raised when a route needs the model but no valid bundle is loaded."""


class BundleError(ValueError):
    """The bundle is missing, incomplete or inconsistent."""


@dataclass(frozen=True)
class LoadedBundle:
    """Everything the API serves about the loaded model, immutable after loading."""

    pipeline: Any
    metadata: dict[str, Any]
    evaluation: dict[str, Any]
    selection: dict[str, Any]
    input_profile: dict[str, Any]
    policy: dict[str, Any]
    manifest: dict[str, Any]
    loaded_at: datetime

    @property
    def artifact_sha256(self) -> str:
        return self.metadata["artifact_sha256"]

    @property
    def decision_threshold(self) -> float:
        return float(self.metadata["decision_threshold"])

    @property
    def model_version(self) -> str:
        """Registry version once promoted (phase 12); until then a content-derived id."""
        registered = self.metadata.get("model_version")
        if registered:
            return str(registered)
        return f"{self.metadata['config']}-{self.artifact_sha256[:12]}"

    @property
    def model_version_source(self) -> str:
        return "registry" if self.metadata.get("model_version") else "artifact_sha256"


def _verify_manifest(model_dir: Path) -> dict[str, Any]:
    manifest_path = model_dir / "manifest.json"
    if not manifest_path.is_file():
        raise BundleError(
            f"manifest.json not found in {model_dir.name}/ (run python -m ml.package)"
        )
    manifest = read_json(manifest_path)
    for name in REQUIRED_FILES:
        entry = manifest.get("files", {}).get(name)
        path = model_dir / name
        if entry is None or not path.is_file():
            raise BundleError(f"bundle file missing: {name}")
        if sha256_file(path) != entry["sha256"]:
            raise BundleError(f"integrity check failed for {name} (sha256 differs from manifest)")
    return manifest


def load_bundle(model_dir: Path) -> LoadedBundle:
    """Verify and load a bundle directory; raise ``BundleError`` if anything is wrong."""
    manifest = _verify_manifest(model_dir)
    metadata = read_json(model_dir / "metadata.json")
    evaluation = read_json(model_dir / "evaluation.json")
    if metadata["artifact_sha256"] != manifest["artifact_sha256"]:
        raise BundleError("metadata.json does not describe model.joblib")
    if evaluation.get("artifact_sha256") != manifest["artifact_sha256"]:
        raise BundleError("evaluation.json was produced for another artifact")
    if list(metadata["input_features"]) != list(FEATURES):
        raise BundleError("model input features differ from ml.features.FEATURES")
    bundle = LoadedBundle(
        pipeline=joblib.load(model_dir / "model.joblib"),
        metadata=metadata,
        evaluation=evaluation,
        selection=read_json(model_dir / "selection.json"),
        input_profile=read_json(model_dir / "input_profile.json"),
        policy=read_json(model_dir / "promotion_policy.json"),
        manifest=manifest,
        loaded_at=datetime.now(UTC),
    )
    # Warm-up + smoke check: score one reference row (training medians, type of majority).
    reference = reference_input(bundle.input_profile)
    score = float(bundle.pipeline.predict_proba(pd.DataFrame([reference]))[0, 1])
    if not 0.0 <= score <= 1.0:
        raise BundleError(f"smoke prediction out of [0, 1]: {score}")
    return bundle


def reference_input(input_profile: dict[str, Any]) -> dict[str, Any]:
    """Typical input: median of each numeric feature, most frequent product type."""
    shares = input_profile["product_type_share"]
    row: dict[str, Any] = {"product_type": max(shares, key=shares.get)}
    for name in NUMERIC_FEATURES:
        row[name] = input_profile["numeric"][name]["median"]
    return row


@dataclass
class ScoredInput:
    risk_score: float
    prediction: int
    label: str
    out_of_range: list[dict[str, Any]] = field(default_factory=list)
    score_band: dict[str, Any] | None = None


class ModelService:
    """Holds the loaded bundle (or the reason it could not be loaded)."""

    def __init__(self, model_dir: Path) -> None:
        self.model_dir = model_dir
        self.bundle: LoadedBundle | None = None
        self.load_error: str | None = None
        self.load_duration_seconds: float | None = None

    def load(self) -> None:
        start = perf_counter()
        try:
            self.bundle = load_bundle(self.model_dir)
            self.load_error = None
        except Exception as exc:  # any failure leaves the API up but not ready
            self.bundle = None
            self.load_error = f"{type(exc).__name__}: {exc}"
            LOGGER.error("model bundle not loaded", extra={"event": "model_load_failed"})
            LOGGER.error(self.load_error)
        self.load_duration_seconds = round(perf_counter() - start, 4)
        if self.bundle is not None:
            LOGGER.info(
                "model loaded: %s in %.3fs",
                self.bundle.model_version,
                self.load_duration_seconds,
                extra={"event": "model_loaded"},
            )

    @property
    def ready(self) -> bool:
        return self.bundle is not None

    def require(self) -> LoadedBundle:
        if self.bundle is None:
            raise ModelNotReadyError(self.load_error or "model not loaded")
        return self.bundle

    def score(self, row: dict[str, Any]) -> ScoredInput:
        """Score one validated input row."""
        bundle = self.require()
        frame = pd.DataFrame([row], columns=list(FEATURES))
        risk = float(bundle.pipeline.predict_proba(frame)[0, 1])
        prediction = int(risk >= bundle.decision_threshold)
        return ScoredInput(
            risk_score=risk,
            prediction=prediction,
            label=TARGET_LABELS[prediction],
            out_of_range=out_of_range(row, bundle.input_profile),
            score_band=score_band(risk, bundle.evaluation.get("score_bands", [])),
        )


def out_of_range(row: dict[str, Any], input_profile: dict[str, Any]) -> list[dict[str, Any]]:
    """Inputs outside the range observed in the training set (model extrapolates)."""
    flagged = []
    for name in NUMERIC_FEATURES:
        observed = input_profile["numeric"][name]
        value = float(row[name])
        if value < observed["min"] or value > observed["max"]:
            flagged.append(
                {
                    "field": name,
                    "value": value,
                    "observed_min": observed["min"],
                    "observed_max": observed["max"],
                }
            )
    return flagged


def score_band(score: float, bands: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Validation band containing ``score`` (bands are contiguous and cover [0, 1])."""
    if not bands:
        return None
    lows = np.array([b["low"] for b in bands])
    index = int(np.clip(np.searchsorted(lows, score, side="right") - 1, 0, len(bands) - 1))
    return bands[index]
