"""Classification metrics for an imbalanced binary problem (class 1 = failure)."""

from typing import Any

import numpy as np
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    balanced_accuracy_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)

DEFAULT_THRESHOLD = 0.5


def classification_metrics(
    y_true: Any, y_score: Any, threshold: float = DEFAULT_THRESHOLD
) -> dict[str, Any]:
    """Compute threshold-based and ranking metrics from failure scores.

    ``y_score`` is the model's ``predict_proba[:, 1]``. Ranking metrics (ROC-AUC, Average
    Precision) do not depend on the threshold; the others use ``score >= threshold``.
    """
    y_true = np.asarray(y_true).astype(int)
    y_score = np.asarray(y_score, dtype=float)
    y_pred = (y_score >= threshold).astype(int)
    tn, fp, fn, tp = confusion_matrix(y_true, y_pred, labels=[0, 1]).ravel()
    return {
        "threshold": threshold,
        "n_samples": int(len(y_true)),
        "n_failures": int(y_true.sum()),
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "balanced_accuracy": float(balanced_accuracy_score(y_true, y_pred)),
        "precision_failure": float(precision_score(y_true, y_pred, zero_division=0)),
        "recall_failure": float(recall_score(y_true, y_pred, zero_division=0)),
        "f1_failure": float(f1_score(y_true, y_pred, zero_division=0)),
        "f1_macro": float(f1_score(y_true, y_pred, average="macro", zero_division=0)),
        "roc_auc": float(roc_auc_score(y_true, y_score)),
        "average_precision": float(average_precision_score(y_true, y_score)),
        "brier_score": float(brier_score_loss(y_true, y_score)),
        "confusion_matrix": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)},
    }
