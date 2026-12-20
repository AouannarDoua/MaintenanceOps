"""Single source of truth for column names, feature lists and input plausibility bounds.

Shared by data validation, preparation, training, the FastAPI schemas and the tests,
so that the model and the API can never disagree on what a feature is.

Leakage policy
--------------
``twf, hdf, pwf, osf, rnf`` are failure-mode flags recorded *with* the failure: they
describe the target, they are not known before it. ``udi`` and ``product_id`` are
identifiers (``product_id`` also duplicates ``product_type`` in its first letter).
None of them may ever be used as a model feature.
"""

from typing import Final

# Raw UCI column name -> snake_case name used everywhere in the project.
# snake_case is also required by XGBoost, which rejects '[', ']' and '<' in feature names.
RENAME_MAP: Final[dict[str, str]] = {
    "UDI": "udi",
    "Product ID": "product_id",
    "Type": "product_type",
    "Air temperature [K]": "air_temperature",
    "Process temperature [K]": "process_temperature",
    "Rotational speed [rpm]": "rotational_speed",
    "Torque [Nm]": "torque",
    "Tool wear [min]": "tool_wear",
    "Machine failure": "machine_failure",
    "TWF": "twf",
    "HDF": "hdf",
    "PWF": "pwf",
    "OSF": "osf",
    "RNF": "rnf",
}
RAW_COLUMNS: Final[tuple[str, ...]] = tuple(RENAME_MAP)

ROW_ID: Final[str] = "udi"  # kept in split files for traceability, never a feature
ID_COLUMNS: Final[tuple[str, ...]] = ("udi", "product_id")
LEAKAGE_COLUMNS: Final[tuple[str, ...]] = ("twf", "hdf", "pwf", "osf", "rnf")
TARGET: Final[str] = "machine_failure"

CATEGORICAL_FEATURES: Final[tuple[str, ...]] = ("product_type",)
NUMERIC_FEATURES: Final[tuple[str, ...]] = (
    "air_temperature",
    "process_temperature",
    "rotational_speed",
    "torque",
    "tool_wear",
)
FEATURES: Final[tuple[str, ...]] = CATEGORICAL_FEATURES + NUMERIC_FEATURES

# Columns of every prepared file (splits, training set, processed data), in this order.
PREPARED_COLUMNS: Final[tuple[str, ...]] = (ROW_ID, *FEATURES, TARGET)

PRODUCT_TYPES: Final[tuple[str, ...]] = ("L", "M", "H")

# Physical plausibility bounds (inclusive). Deliberately wider than the observed data
# (see docs/DATA_CARD.md): they reject impossible inputs, they are NOT operating limits
# and they do not mean the model is reliable anywhere inside them.
FEATURE_BOUNDS: Final[dict[str, tuple[float, float]]] = {
    "air_temperature": (250.0, 350.0),  # K  (observed 295.3 - 304.5)
    "process_temperature": (250.0, 400.0),  # K  (observed 305.7 - 313.8)
    "rotational_speed": (1.0, 5000.0),  # rpm (observed 1168 - 2886), must be > 0
    "torque": (0.0, 150.0),  # Nm  (observed 3.8 - 76.6)
    "tool_wear": (0.0, 500.0),  # min (observed 0 - 253)
}

TARGET_LABELS: Final[dict[int, str]] = {0: "normal", 1: "failure_risk"}
