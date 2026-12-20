"""Project paths and validated access to ``params.yaml``."""

from pathlib import Path
from typing import Literal, Self

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

REPO_ROOT = Path(__file__).resolve().parents[1]

PARAMS_PATH = REPO_ROOT / "params.yaml"
RAW_CSV = REPO_ROOT / "data" / "raw" / "ai4i2020.csv"
SPLITS_DIR = REPO_ROOT / "data" / "splits"
TRAIN_DIR = REPO_ROOT / "data" / "train"
PROCESSED_DIR = REPO_ROOT / "data" / "processed"
VALIDATION_REPORTS_DIR = REPO_ROOT / "reports" / "validation"
MODELS_DIR = REPO_ROOT / "models"
MODEL_FILE = "model.joblib"
METADATA_FILE = "metadata.json"

SPLIT_NAMES = ("train_pool_d1", "train_pool_reserve", "validation", "test")
DATASET_VERSIONS = ("D1", "D2")


class SplitParams(BaseModel):
    """Proportions of the frozen stratified split."""

    model_config = ConfigDict(extra="forbid")

    validation_size: float = Field(gt=0, lt=0.5)
    test_size: float = Field(gt=0, lt=0.5)
    d1_fraction_of_pool: float = Field(gt=0, lt=1)

    @model_validator(mode="after")
    def _leave_a_training_pool(self) -> Self:
        if self.validation_size + self.test_size >= 0.6:
            raise ValueError("validation_size + test_size must leave at least 40% for training")
        return self


class FeatureParams(BaseModel):
    """Feature engineering switch (physics features inside the pipeline)."""

    model_config = ConfigDict(extra="forbid")

    engineered: bool


class ModelParams(BaseModel):
    """Model configuration (C1, C2, ...)."""

    model_config = ConfigDict(extra="forbid")

    config_name: str = Field(min_length=1)
    architecture: Literal["RandomForestClassifier", "LogisticRegression", "XGBClassifier"]
    n_estimators: int = Field(gt=0)
    max_depth: int | None = Field(default=None, gt=0)
    random_state: int
    class_weight: Literal["balanced"] | None = None


class Params(BaseModel):
    """Root of ``params.yaml``."""

    model_config = ConfigDict(extra="forbid")

    seed: int
    split: SplitParams
    features: FeatureParams
    model: ModelParams


def load_params(path: Path = PARAMS_PATH) -> Params:
    """Load and validate ``params.yaml``; raises ``pydantic.ValidationError`` if invalid."""
    with path.open(encoding="utf-8") as handle:
        return Params.model_validate(yaml.safe_load(handle))
