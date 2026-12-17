"""Model Card built from the LOADED bundle (never from "the latest" registry entry).

Figures quoted in the limitations are read from the bundle's own evaluation reports, so
the card can never contradict the metrics served by ``/model/performance``.
"""

from typing import Any

from app.model_service import LoadedBundle

INTENDED_USE = [
    "Academic prototype of predictive maintenance on the synthetic AI4I 2020 dataset (UCI).",
    "Ranks machine states by failure risk to prioritise inspections; a human decides.",
]
OUT_OF_SCOPE = [
    "Any safety-critical or automatic shutdown decision.",
    "Real production machines: the model has never been validated on real sensor data.",
]
METRIC_KEYS = (
    "f1_macro",
    "recall_failure",
    "precision_failure",
    "average_precision",
    "roc_auc",
    "brier_score",
    "balanced_accuracy",
    "accuracy",
)


def limitations(bundle: LoadedBundle) -> list[str]:
    evaluation = bundle.evaluation
    metrics = evaluation["metrics"]
    calibration = evaluation.get("calibration", {})
    items = [
        "Trained and evaluated on synthetic data (AI4I 2020); real-world performance is unknown.",
    ]
    if calibration:
        items.append(
            "The risk score is NOT a calibrated probability: on the validation set the mean "
            f"score is {calibration['mean_predicted_score']:.3f} while the observed failure "
            f"rate is {calibration['observed_failure_rate']:.3f} (the model over-estimates risk)."
        )
    recall_ci = evaluation.get("bootstrap", {}).get("recall_failure")
    if recall_ci:
        items.append(
            f"Small validation set ({metrics['n_failures']} failures out of "
            f"{metrics['n_samples']} rows): failure recall 95% bootstrap interval "
            f"[{recall_ci['ci95_low']:.2f}, {recall_ci['ci95_high']:.2f}]."
        )
    fn_modes = bundle.selection.get("study", {}).get("false_negatives_by_mode", {})
    served = next((v for k, v in fn_modes.items() if "artifact" in k), None)
    if served:
        detail = ", ".join(f"{k}: {v}" for k, v in served.items())
        items.append(
            "Missed failures on validation by failure mode "
            f"({detail}): tool-wear and random failures are hard to anticipate from these inputs."
        )
    items.append(
        "Inputs outside the range observed in training are accepted but are extrapolations; "
        "the API flags them in 'out_of_range'."
    )
    items.append("The final test set has not been used yet; it is reserved for the final report.")
    return items


def build_model_card(bundle: LoadedBundle) -> dict[str, Any]:
    m = bundle.metadata
    evaluation = bundle.evaluation
    return {
        "model_version": bundle.model_version,
        "model_version_source": bundle.model_version_source,
        "loaded_at": bundle.loaded_at,
        "architecture": m["architecture"],
        "config": m["config"],
        "params": m["params"],
        "feature_engineering": m.get("feature_engineering"),
        "input_features": m["input_features"],
        "product_types": m.get("product_types"),
        "labels": m.get("labels"),
        "decision_threshold": bundle.decision_threshold,
        "score_is_calibrated": False,
        "training": {
            "dataset_version": m["dataset_version"],
            "train_rows": m.get("train_rows"),
            "train_failures": m.get("train_failures"),
            "train_data_sha256": m.get("train_data_sha256"),
            "training_date": m.get("training_date"),
            "training_duration_seconds": m.get("training_duration_seconds"),
        },
        "traceability": {
            "artifact_sha256": m["artifact_sha256"],
            "artifact_size_bytes": m.get("artifact_size_bytes"),
            "git_commit": m.get("git_commit"),
            "git_dirty": m.get("git_dirty"),
            "dvc_hash": m.get("dvc_hash"),
            "mlflow_run_id": m.get("mlflow_run_id"),
            "validation_set_sha256": evaluation.get("validation_set_sha256"),
            "registered_model": (m.get("registry") or {}).get("registered_model"),
            "registry_version": (m.get("registry") or {}).get("version"),
        },
        "runtime": {
            "python_version": m.get("python_version"),
            "library_versions": m.get("library_versions"),
        },
        "validation_metrics": {
            "dataset": evaluation.get("evaluated_on"),
            "threshold": evaluation["metrics"]["threshold"],
            "n_samples": evaluation["metrics"]["n_samples"],
            "n_failures": evaluation["metrics"]["n_failures"],
            **{k: evaluation["metrics"][k] for k in METRIC_KEYS if k in evaluation["metrics"]},
        },
        "promotion_policy": {
            "policy_version": bundle.policy.get("policy_version"),
            "status": bundle.policy.get("status"),
            "frozen_on": bundle.policy.get("frozen_on"),
            "absolute_thresholds": bundle.policy.get("absolute_thresholds"),
            "non_regression_tolerance": bundle.policy.get("non_regression_tolerance"),
        },
        "intended_use": INTENDED_USE,
        "out_of_scope": OUT_OF_SCOPE,
        "limitations": limitations(bundle),
    }
