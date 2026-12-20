"""Feature contract and leakage-prevention tests."""

from ml import features as f


def test_leakage_columns_are_never_features() -> None:
    assert not set(f.LEAKAGE_COLUMNS) & set(f.FEATURES)
    assert set(f.LEAKAGE_COLUMNS) == {"twf", "hdf", "pwf", "osf", "rnf"}


def test_identifiers_and_target_are_never_features() -> None:
    assert not set(f.ID_COLUMNS) & set(f.FEATURES)
    assert f.TARGET not in f.FEATURES
    assert f.ROW_ID not in f.FEATURES


def test_exactly_six_input_features() -> None:
    assert f.FEATURES == (
        "product_type",
        "air_temperature",
        "process_temperature",
        "rotational_speed",
        "torque",
        "tool_wear",
    )


def test_rename_map_covers_raw_schema_with_snake_case() -> None:
    assert len(f.RENAME_MAP) == 14
    for new_name in f.RENAME_MAP.values():
        assert new_name == new_name.lower()
        assert not set(new_name) & set("[]< ")  # XGBoost-safe


def test_prepared_columns_are_row_id_features_target() -> None:
    assert (f.ROW_ID, *f.FEATURES, f.TARGET) == f.PREPARED_COLUMNS


def test_bounds_defined_and_ordered_for_every_numeric_feature() -> None:
    assert set(f.FEATURE_BOUNDS) == set(f.NUMERIC_FEATURES)
    for low, high in f.FEATURE_BOUNDS.values():
        assert low < high
    assert f.FEATURE_BOUNDS["rotational_speed"][0] > 0


def test_product_types_and_labels() -> None:
    assert f.PRODUCT_TYPES == ("L", "M", "H")
    assert f.TARGET_LABELS == {0: "normal", 1: "failure_risk"}
