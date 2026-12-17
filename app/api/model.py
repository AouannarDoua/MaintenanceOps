"""What the loaded model is, what it accepts and how it performed on the validation set."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends

from app.api.deps import get_model_service
from app.model_card import build_model_card
from app.model_service import ModelService, reference_input
from app.schemas import ErrorResponse
from ml.features import FEATURE_BOUNDS, NUMERIC_FEATURES, PRODUCT_TYPES

router = APIRouter(tags=["model"])
NOT_READY = {503: {"model": ErrorResponse, "description": "Model not loaded"}}

FIELD_INFO = {
    "air_temperature": ("Air temperature", "K", 0.1),
    "process_temperature": ("Process temperature", "K", 0.1),
    "rotational_speed": ("Rotational speed", "rpm", 1),
    "torque": ("Torque", "Nm", 0.1),
    "tool_wear": ("Tool wear", "min", 1),
}
PRODUCT_LABELS = {"L": "Low", "M": "Medium", "H": "High"}


@router.get("/model-card", summary="Model Card of the model actually loaded", responses=NOT_READY)
def model_card(service: Annotated[ModelService, Depends(get_model_service)]) -> dict[str, Any]:
    return build_model_card(service.require())


@router.get(
    "/model/input-schema",
    summary="Accepted inputs: hard bounds, training range and reference values",
    responses=NOT_READY,
)
def input_schema(service: Annotated[ModelService, Depends(get_model_service)]) -> dict[str, Any]:
    profile = service.require().input_profile
    shares = profile["product_type_share"]
    numeric = []
    for name in NUMERIC_FEATURES:
        label, unit, step = FIELD_INFO[name]
        low, high = FEATURE_BOUNDS[name]
        numeric.append(
            {
                "name": name,
                "label": label,
                "unit": unit,
                "step": step,
                "min": low,
                "max": high,
                "observed": profile["numeric"][name],
            }
        )
    return {
        "product_type": {
            "name": "product_type",
            "label": "Product quality variant",
            "options": [
                {"value": p, "label": PRODUCT_LABELS[p], "training_share": shares.get(p)}
                for p in PRODUCT_TYPES
            ],
        },
        "numeric": numeric,
        "constraints": [
            {
                "rule": "process_temperature >= air_temperature",
                "fields": ["process_temperature", "air_temperature"],
                "message": "Process temperature must be greater than or equal to air temperature.",
            }
        ],
        "reference_input": reference_input(profile),
        "profile_source": {"description": profile.get("source"), "rows": profile.get("rows")},
    }


@router.get(
    "/model/performance",
    summary="Validation-set evaluation of the loaded model and model-selection evidence",
    responses=NOT_READY,
)
def performance(service: Annotated[ModelService, Depends(get_model_service)]) -> dict[str, Any]:
    bundle = service.require()
    evaluation = bundle.evaluation
    selection = bundle.selection
    return {
        "model_version": bundle.model_version,
        "artifact_sha256": bundle.artifact_sha256,
        "config": bundle.metadata["config"],
        "evaluated_on": evaluation.get("evaluated_on"),
        "validation_set_sha256": evaluation.get("validation_set_sha256"),
        "test_set_used": False,
        "decision_threshold": evaluation.get("decision_threshold"),
        "metrics": evaluation["metrics"],
        "bootstrap": evaluation.get("bootstrap"),
        "curves": evaluation.get("curves"),
        "threshold_sweep": evaluation.get("threshold_sweep"),
        "calibration": evaluation.get("calibration"),
        "score_bands": evaluation.get("score_bands"),
        "comparison": selection.get("comparison"),
        "study": selection.get("study"),
    }
