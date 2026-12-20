"""Preprocessing, optional physics-based feature engineering and model pipeline factory.

The whole chain is ONE scikit-learn ``Pipeline`` saved as ONE joblib artifact:

    raw 6 features (DataFrame)
      -> PhysicsFeatures   (optional: temp_diff, power_w, strain)
      -> ColumnTransformer (StandardScaler on numeric, OneHotEncoder on product_type)
      -> classifier        (LogisticRegression | RandomForestClassifier | XGBClassifier)

The API therefore only ever sends the 6 raw features; any derived feature is computed
inside the artifact, so training and serving cannot diverge.

Note: ``PhysicsFeatures`` lives in this module, so any process that unpickles the
artifact (FastAPI image, MLflow) must be able to import ``ml.preprocess``.
"""

from typing import Any

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from ml.features import CATEGORICAL_FEATURES, FEATURES, NUMERIC_FEATURES, PRODUCT_TYPES

ENGINEERED_FEATURES: tuple[str, ...] = ("temp_diff", "power_w", "strain")
SUPPORTED_ARCHITECTURES = ("LogisticRegression", "RandomForestClassifier", "XGBClassifier")


class PhysicsFeatures(TransformerMixin, BaseEstimator):
    """Add physically meaningful features derived from the raw inputs (stateless).

    * ``temp_diff`` = process - air temperature (K)      -> heat dissipation failures
    * ``power_w``   = torque x angular speed (W)          -> power failures
    * ``strain``    = tool wear x torque (min.Nm)         -> overstrain failures
    """

    def __init__(self, enabled: bool = True) -> None:
        self.enabled = enabled

    def fit(self, X: pd.DataFrame, y: Any = None) -> "PhysicsFeatures":  # noqa: N803
        """Stateless: only records the input columns."""
        self.feature_names_in_ = np.asarray(X.columns, dtype=object)
        return self

    def transform(self, X: pd.DataFrame) -> pd.DataFrame:  # noqa: N803
        out = X.copy()
        if self.enabled:
            out["temp_diff"] = out["process_temperature"] - out["air_temperature"]
            out["power_w"] = out["torque"] * out["rotational_speed"] * 2.0 * np.pi / 60.0
            out["strain"] = out["tool_wear"] * out["torque"]
        return out

    def get_feature_names_out(self, input_features: Any = None) -> np.ndarray:
        names = list(self.feature_names_in_)
        return np.asarray(
            names + list(ENGINEERED_FEATURES) if self.enabled else names, dtype=object
        )


def numeric_columns(engineered: bool) -> list[str]:
    """Numeric columns seen by the ColumnTransformer."""
    return list(NUMERIC_FEATURES) + (list(ENGINEERED_FEATURES) if engineered else [])


def build_preprocessor(engineered: bool) -> ColumnTransformer:
    """Scale numeric columns, one-hot encode ``product_type`` with a fixed category order."""
    return ColumnTransformer(
        transformers=[
            ("numeric", StandardScaler(), numeric_columns(engineered)),
            (
                "categorical",
                OneHotEncoder(
                    categories=[list(PRODUCT_TYPES)],
                    handle_unknown="error",
                    sparse_output=False,
                ),
                list(CATEGORICAL_FEATURES),
            ),
        ],
        remainder="drop",  # anything that is not a declared feature never reaches the model
        verbose_feature_names_out=False,
    )


def build_classifier(architecture: str, params: dict[str, Any], y_train: pd.Series | None = None):
    """Instantiate a classifier with class-imbalance handling.

    * LogisticRegression / RandomForest: ``class_weight`` (``"balanced"`` by default here).
    * XGBoost: ``scale_pos_weight = negatives / positives`` computed on the training labels
      (requires ``y_train``) unless explicitly given.
    ``n_jobs=1`` keeps training deterministic and single-row inference latency low.
    """
    params = dict(params)
    if architecture == "LogisticRegression":
        params.setdefault("class_weight", "balanced")
        params.setdefault("max_iter", 2000)
        return LogisticRegression(**params)
    if architecture == "RandomForestClassifier":
        params.setdefault("n_jobs", 1)
        return RandomForestClassifier(**params)
    if architecture == "XGBClassifier":
        from xgboost import XGBClassifier  # training-only dependency, not in the serving image

        if "scale_pos_weight" not in params:
            if y_train is None:
                raise ValueError("y_train is required to compute scale_pos_weight for XGBoost")
            positives = int(np.sum(y_train == 1))
            if positives == 0:
                raise ValueError("training labels contain no positive sample")
            params["scale_pos_weight"] = float(np.sum(y_train == 0)) / positives
        params.setdefault("n_jobs", 1)
        params.setdefault("eval_metric", "aucpr")
        params.setdefault("tree_method", "hist")
        return XGBClassifier(**params)
    raise ValueError(
        f"unsupported architecture '{architecture}', expected {SUPPORTED_ARCHITECTURES}"
    )


def build_pipeline(
    architecture: str,
    params: dict[str, Any],
    engineered: bool,
    y_train: pd.Series | None = None,
) -> Pipeline:
    """Full pipeline: feature engineering -> preprocessing -> classifier."""
    return Pipeline(
        steps=[
            ("features", PhysicsFeatures(enabled=engineered)),
            ("preprocess", build_preprocessor(engineered)),
            ("model", build_classifier(architecture, params, y_train)),
        ]
    )


def split_features_target(frame: pd.DataFrame, target: str) -> tuple[pd.DataFrame, pd.Series]:
    """Select exactly the 6 model features (drops ``udi``) and the target."""
    return frame[list(FEATURES)].copy(), frame[target].astype(int)
