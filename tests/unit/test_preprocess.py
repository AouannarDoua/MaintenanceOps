"""Preprocessing, encoding, feature engineering and pipeline factory tests."""

import numpy as np
import pandas as pd
import pytest

from ml.features import FEATURES, TARGET
from ml.prepare_data import clean_raw
from ml.preprocess import (
    ENGINEERED_FEATURES,
    PhysicsFeatures,
    build_classifier,
    build_pipeline,
    build_preprocessor,
    split_features_target,
)
from tests.conftest import make_raw_frame

RF_PARAMS = {"n_estimators": 20, "max_depth": 5, "random_state": 42, "class_weight": "balanced"}


@pytest.fixture
def xy() -> tuple[pd.DataFrame, pd.Series]:
    return split_features_target(clean_raw(make_raw_frame(n_rows=600, seed=5)), TARGET)


def test_split_features_target_keeps_only_the_six_features(xy) -> None:
    x, y = xy
    assert tuple(x.columns) == FEATURES
    assert "udi" not in x.columns
    assert set(y.unique()) == {0, 1}


def test_physics_features_values() -> None:
    row = pd.DataFrame(
        [
            {
                "product_type": "L",
                "air_temperature": 300.0,
                "process_temperature": 310.5,
                "rotational_speed": 1500.0,
                "torque": 40.0,
                "tool_wear": 100.0,
            }
        ]
    )
    out = PhysicsFeatures().fit(row).transform(row)
    assert out.loc[0, "temp_diff"] == pytest.approx(10.5)
    assert out.loc[0, "power_w"] == pytest.approx(40.0 * 1500.0 * 2 * np.pi / 60)  # ~6283 W
    assert out.loc[0, "strain"] == pytest.approx(4000.0)
    assert list(PhysicsFeatures().fit(row).get_feature_names_out()) == [
        *row.columns,
        *ENGINEERED_FEATURES,
    ]


def test_physics_features_disabled_is_identity(xy) -> None:
    x, _ = xy
    transformer = PhysicsFeatures(enabled=False).fit(x)
    pd.testing.assert_frame_equal(transformer.transform(x), x)
    assert list(transformer.get_feature_names_out()) == list(x.columns)


def test_physics_features_does_not_mutate_input(xy) -> None:
    x, _ = xy
    before = x.copy()
    PhysicsFeatures().fit(x).transform(x)
    pd.testing.assert_frame_equal(x, before)


@pytest.mark.parametrize("engineered", [False, True])
def test_preprocessor_output_columns(xy, engineered: bool) -> None:
    x, _ = xy
    pre = build_preprocessor(engineered)
    out = pre.fit_transform(PhysicsFeatures(engineered).fit_transform(x))
    names = list(pre.get_feature_names_out())
    assert out.shape == (len(x), 5 + 3 * engineered + 3)
    assert names[-3:] == ["product_type_L", "product_type_M", "product_type_H"]


def test_one_hot_encoding_is_fixed_and_rejects_unknown_category(xy) -> None:
    x, _ = xy
    pre = build_preprocessor(False).fit(x)
    encoded = pre.transform(x.head(1).assign(product_type="H"))
    assert list(encoded[0, -3:]) == [0.0, 0.0, 1.0]
    with pytest.raises(ValueError):
        pre.transform(x.head(1).assign(product_type="X"))


def test_extra_columns_never_reach_the_model(xy) -> None:
    """A leaky column passed by mistake is dropped by the ColumnTransformer."""
    x, y = xy
    model = build_pipeline("RandomForestClassifier", RF_PARAMS, True, y).fit(x, y)
    leaky = x.assign(twf=y.values, udi=np.arange(len(x)))
    np.testing.assert_array_equal(model.predict_proba(x), model.predict_proba(leaky))


@pytest.mark.parametrize(
    ("architecture", "params"),
    [
        ("LogisticRegression", {"alpha": 1.0, "random_state": 0}),
        ("RandomForestClassifier", RF_PARAMS),
        ("XGBClassifier", {"n_estimators": 20, "max_depth": 3, "random_state": 0}),
    ],
)
def test_every_architecture_fits_and_outputs_probabilities(xy, architecture, params) -> None:
    x, y = xy
    model = build_pipeline(architecture, params, True, y).fit(x, y)
    proba = model.predict_proba(x.head(10))
    assert proba.shape == (10, 2)
    assert np.allclose(proba.sum(axis=1), 1.0)
    assert ((proba >= 0) & (proba <= 1)).all()


def test_class_imbalance_handling(xy) -> None:
    _, y = xy
    assert build_classifier("LogisticRegression", {}).class_weight == "balanced"
    assert build_classifier("RandomForestClassifier", RF_PARAMS).class_weight == "balanced"
    xgb = build_classifier("XGBClassifier", {}, y)
    assert xgb.get_params()["scale_pos_weight"] == pytest.approx((y == 0).sum() / (y == 1).sum())


def test_xgboost_requires_labels_or_explicit_weight() -> None:
    with pytest.raises(ValueError, match="y_train is required"):
        build_classifier("XGBClassifier", {})
    with pytest.raises(ValueError, match="no positive"):
        build_classifier("XGBClassifier", {}, pd.Series([0, 0, 0]))
    assert build_classifier("XGBClassifier", {"scale_pos_weight": 3.0}).get_params()[
        "scale_pos_weight"
    ] == pytest.approx(3.0)


def test_unknown_architecture_rejected() -> None:
    with pytest.raises(ValueError, match="unsupported architecture"):
        build_classifier("SVC", {})


def test_training_is_deterministic(xy) -> None:
    x, y = xy
    first = build_pipeline("RandomForestClassifier", RF_PARAMS, True, y).fit(x, y)
    second = build_pipeline("RandomForestClassifier", RF_PARAMS, True, y).fit(x, y)
    np.testing.assert_array_equal(first.predict_proba(x), second.predict_proba(x))
