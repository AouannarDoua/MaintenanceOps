"""Request / response contracts of the public API (documented in docs/DEVOPS_HANDOFF.md §4).

Input bounds come from ``ml.features.FEATURE_BOUNDS``: the API and the model can never
disagree on what a valid input is.
"""

from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator
from pydantic_core import PydanticCustomError

from ml.features import FEATURE_BOUNDS


class _Model(BaseModel):
    model_config = ConfigDict(protected_namespaces=())


def _bounded(name: str, description: str) -> Any:
    low, high = FEATURE_BOUNDS[name]
    # strict: JSON numbers only (no "300" strings, no booleans); ints are accepted.
    return Annotated[
        float, Field(ge=low, le=high, strict=True, allow_inf_nan=False, description=description)
    ]


ProductType = Literal["L", "M", "H"]
Label = Literal["normal", "failure_risk"]


class PredictionInput(_Model):
    """The six raw machine readings. Unknown fields are rejected."""

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                {
                    "product_type": "M",
                    "air_temperature": 300.0,
                    "process_temperature": 310.0,
                    "rotational_speed": 1500,
                    "torque": 40.0,
                    "tool_wear": 100,
                }
            ]
        },
    )

    product_type: ProductType = Field(description="Product quality variant: L, M or H")
    air_temperature: _bounded("air_temperature", "Air temperature [K]")
    process_temperature: _bounded("process_temperature", "Process temperature [K]")
    rotational_speed: _bounded("rotational_speed", "Rotational speed [rpm]")
    torque: _bounded("torque", "Torque [Nm]")
    tool_wear: _bounded("tool_wear", "Tool wear [min]")

    @field_validator("process_temperature")
    @classmethod
    def _process_not_colder_than_air(cls, value: float, info: ValidationInfo) -> float:
        air = info.data.get("air_temperature")
        if air is not None and value < air:
            raise PydanticCustomError(
                "process_below_air",
                "must be greater than or equal to air_temperature ({air})",
                {"air": air},
            )
        return value


class OutOfRange(_Model):
    field: str
    value: float
    observed_min: float
    observed_max: float


class ScoreBand(_Model):
    """Validation machines whose score fell in the same band as this prediction."""

    low: float
    high: float
    n: int
    failures: int
    observed_failure_rate: float | None


class PredictionResponse(_Model):
    id: int | None = Field(description="History id; null if the prediction could not be stored")
    created_at: datetime
    prediction: Literal[0, 1]
    label: Label
    risk_score: float = Field(
        description="Model risk score in [0, 1]. NOT a calibrated probability of failure."
    )
    decision_threshold: float
    calibrated: Literal[False] = False
    model_version: str
    artifact_sha256: str
    out_of_range: list[OutOfRange]
    score_band: ScoreBand | None
    stored: bool


class PredictionRecordOut(_Model):
    id: int
    created_at: datetime
    product_type: ProductType
    air_temperature: float
    process_temperature: float
    rotational_speed: float
    torque: float
    tool_wear: float
    risk_score: float
    prediction: Literal[0, 1]
    label: Label
    decision_threshold: float
    model_version: str
    artifact_sha256: str
    latency_ms: float
    out_of_range: bool


class PredictionPage(_Model):
    items: list[PredictionRecordOut]
    total: int
    limit: int
    offset: int


class ErrorDetail(_Model):
    field: str
    issue: str
    received: Any = None


class ErrorResponse(_Model):
    error: str
    message: str
    details: list[ErrorDetail] | None = None
    request_id: str | None = None
