"""Metric computation tests on hand-checkable examples."""

import pytest

from ml.metrics import classification_metrics


def test_metrics_on_known_example() -> None:
    y_true = [0, 0, 0, 0, 1, 1]
    y_score = [0.1, 0.2, 0.6, 0.3, 0.9, 0.4]  # threshold 0.5 -> preds 0,0,1,0,1,0
    m = classification_metrics(y_true, y_score)
    assert m["confusion_matrix"] == {"tn": 3, "fp": 1, "fn": 1, "tp": 1}
    assert m["accuracy"] == pytest.approx(4 / 6)
    assert m["precision_failure"] == pytest.approx(0.5)
    assert m["recall_failure"] == pytest.approx(0.5)
    assert m["f1_failure"] == pytest.approx(0.5)
    assert m["f1_macro"] == pytest.approx((0.75 + 0.5) / 2)
    assert m["balanced_accuracy"] == pytest.approx((0.75 + 0.5) / 2)
    assert m["n_samples"] == 6
    assert m["n_failures"] == 2


def test_threshold_changes_predictions_not_ranking_metrics() -> None:
    y_true = [0, 0, 1, 1]
    y_score = [0.1, 0.4, 0.35, 0.8]
    low, high = (
        classification_metrics(y_true, y_score, 0.3),
        classification_metrics(y_true, y_score, 0.5),
    )
    assert low["recall_failure"] == 1.0
    assert high["recall_failure"] == 0.5
    assert low["roc_auc"] == high["roc_auc"]
    assert low["average_precision"] == high["average_precision"]


def test_no_positive_prediction_gives_zero_not_error() -> None:
    m = classification_metrics([0, 1, 0, 1], [0.1, 0.2, 0.1, 0.3])
    assert m["precision_failure"] == 0.0
    assert m["recall_failure"] == 0.0
    assert m["confusion_matrix"]["fn"] == 2


def test_perfect_scores() -> None:
    m = classification_metrics([0, 0, 1, 1], [0.0, 0.1, 0.9, 1.0])
    assert m["f1_macro"] == m["roc_auc"] == m["average_precision"] == 1.0
    assert m["brier_score"] == pytest.approx((0 + 0.01 + 0.01 + 0) / 4)
