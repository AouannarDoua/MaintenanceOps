"""Static report figures (PNG). Training-side only: never imported by the API.

Palette: validated categorical slots (1 blue, 2 orange, 3 aqua) in a fixed order, a
neutral gray for baselines, a single-hue blue ramp for magnitudes (confusion matrix).
Every multi-series figure has a legend; identity never relies on color alone (baselines
are also dashed).
"""

from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402
from sklearn.calibration import calibration_curve  # noqa: E402
from sklearn.metrics import (  # noqa: E402
    average_precision_score,
    confusion_matrix,
    precision_recall_curve,
    roc_auc_score,
    roc_curve,
)

SERIES = ("#257de0", "#f47230", "#00b894")  # fixed order: slot 1, 2, 3
BASELINE = "#9c9c9c"
TEXT, TEXT_2, GRID = "#191919", "#666666", "#e6e6e6"
BLUE_RAMP = LinearSegmentedColormap.from_list("blue_ramp", ["#ffffff", "#9dc8f7", "#1757ac"])

STYLE = {
    "savefig.dpi": 150,
    "savefig.bbox": "tight",
    "savefig.facecolor": "white",
    "font.size": 10,
    "axes.titlesize": 11,
    "axes.titleweight": "bold",
    "axes.titlelocation": "left",
    "axes.labelcolor": TEXT_2,
    "axes.edgecolor": BASELINE,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.grid": True,
    "grid.color": GRID,
    "axes.axisbelow": True,
    "xtick.color": TEXT_2,
    "ytick.color": TEXT_2,
    "text.color": TEXT,
    "legend.frameon": False,
    "lines.linewidth": 2,
}


def _save(fig: plt.Figure, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path)
    plt.close(fig)
    return path


def plot_confusion(y_true: Any, y_score: Any, threshold: float, title: str, path: Path) -> Path:
    """Confusion matrix with counts and row percentages."""
    with plt.rc_context(STYLE):
        cm = confusion_matrix(y_true, np.asarray(y_score) >= threshold, labels=[0, 1])
        fig, ax = plt.subplots(figsize=(4.8, 4.2))
        ax.imshow(cm, cmap=BLUE_RAMP)
        ax.grid(False)
        labels = ["Normal (0)", "Failure (1)"]
        ax.set_xticks([0, 1], labels)
        ax.set_yticks([0, 1], labels)
        ax.set_xlabel("Predicted")
        ax.set_ylabel("Actual")
        names = [["TN", "FP"], ["FN", "TP"]]
        for i in range(2):
            for j in range(2):
                share = cm[i, j] / cm[i].sum()
                color = "white" if cm[i, j] > cm.max() * 0.55 else TEXT
                ax.text(
                    j,
                    i,
                    f"{names[i][j]}\n{cm[i, j]}\n({share:.1%} of row)",
                    ha="center",
                    va="center",
                    color=color,
                )
        ax.set_title(title)
        return _save(fig, path)


def plot_roc_pr(curves: dict[str, tuple[Any, Any]], path: Path, prevalence: float) -> Path:
    """ROC and Precision-Recall curves for up to three models plus chance baselines."""
    with plt.rc_context(STYLE):
        fig, (roc_ax, pr_ax) = plt.subplots(1, 2, figsize=(11, 4.6))
        for color, (name, (y, s)) in zip(SERIES, curves.items(), strict=False):
            fpr, tpr, _ = roc_curve(y, s)
            roc_ax.plot(fpr, tpr, color=color, label=f"{name} (AUC {roc_auc_score(y, s):.3f})")
            precision, recall, _ = precision_recall_curve(y, s)
            pr_ax.plot(
                recall,
                precision,
                color=color,
                drawstyle="steps-post",
                label=f"{name} (AP {average_precision_score(y, s):.3f})",
            )
        roc_ax.plot(
            [0, 1], [0, 1], color=BASELINE, linestyle="--", linewidth=1, label="Chance (AUC 0.5)"
        )
        pr_ax.axhline(
            prevalence,
            color=BASELINE,
            linestyle="--",
            linewidth=1,
            label=f"Chance (AP {prevalence:.3f})",
        )
        roc_ax.set(
            xlabel="False positive rate",
            ylabel="True positive rate (recall)",
            title="ROC curve (validation)",
        )
        pr_ax.set(
            xlabel="Recall (failure)",
            ylabel="Precision (failure)",
            title="Precision-Recall curve (validation)",
            ylim=(0, 1.02),
        )
        roc_ax.legend(loc="lower right", fontsize=9)
        pr_ax.legend(loc="lower left", fontsize=9)
        fig.tight_layout()
        return _save(fig, path)


def plot_calibration(curves: dict[str, tuple[Any, Any]], path: Path, n_bins: int = 10) -> Path:
    """Reliability diagram (quantile bins) with the Brier score in the legend."""
    with plt.rc_context(STYLE):
        fig, ax = plt.subplots(figsize=(5.8, 5))
        for color, (name, (y, s)) in zip(SERIES, curves.items(), strict=False):
            observed, predicted = calibration_curve(y, s, n_bins=n_bins, strategy="quantile")
            brier = float(np.mean((np.asarray(s) - np.asarray(y)) ** 2))
            ax.plot(
                predicted,
                observed,
                color=color,
                marker="o",
                markersize=7,
                markeredgecolor="white",
                label=f"{name} (Brier {brier:.4f})",
            )
        ax.plot(
            [0, 1], [0, 1], color=BASELINE, linestyle="--", linewidth=1, label="Perfect calibration"
        )
        ax.set(
            xlabel="Mean predicted score (bin)",
            ylabel="Observed failure rate (bin)",
            xlim=(-0.02, 1.02),
            ylim=(-0.02, 1.02),
        )
        ax.set_title("Calibration (validation, 10 quantile bins)")
        ax.legend(loc="upper left", fontsize=9)
        return _save(fig, path)


def plot_threshold_tradeoff(sweeps: dict[str, list[dict]], chosen: float, path: Path) -> Path:
    """Recall and precision of the failure class versus the decision threshold."""
    with plt.rc_context(STYLE):
        fig, axes = plt.subplots(
            1, len(sweeps), figsize=(5.6 * len(sweeps), 4.2), sharey=True, squeeze=False
        )
        for ax, (name, rows) in zip(axes[0], sweeps.items(), strict=True):
            t = [r["threshold"] for r in rows]
            ax.plot(
                t,
                [r["recall_failure"] for r in rows],
                color=SERIES[0],
                marker="o",
                markersize=5,
                label="Recall (failure)",
            )
            ax.plot(
                t,
                [r["precision_failure"] for r in rows],
                color=SERIES[1],
                marker="s",
                markersize=5,
                label="Precision (failure)",
            )
            ax.plot(
                t,
                [r["f1_macro"] for r in rows],
                color=SERIES[2],
                marker="^",
                markersize=5,
                label="F1 macro",
            )
            ax.axvline(chosen, color=BASELINE, linestyle="--", linewidth=1)
            ax.text(chosen + 0.01, 0.03, f"threshold {chosen}", color=TEXT_2, fontsize=9)
            ax.set(xlabel="Decision threshold", ylim=(0, 1.02), title=name)
        axes[0][0].set_ylabel("Score (validation)")
        axes[0][-1].legend(loc="lower left", fontsize=9)
        fig.suptitle(
            "Decision threshold trade-off (descriptive, validation set)",
            x=0.01,
            ha="left",
            fontweight="bold",
        )
        fig.tight_layout()
        return _save(fig, path)


def plot_error_breakdown(counts: dict[str, int], title: str, path: Path) -> Path:
    """Horizontal bars of error counts per category."""
    with plt.rc_context(STYLE):
        items = sorted(counts.items(), key=lambda kv: kv[1])
        fig, ax = plt.subplots(figsize=(6.5, 0.45 * len(items) + 1.2))
        ax.barh([k for k, _ in items], [v for _, v in items], color=BASELINE, height=0.6)
        for y, (_, v) in enumerate(items):
            ax.text(v + 0.1, y, str(v), va="center")
        ax.grid(axis="y", visible=False)
        ax.set_xlabel("Rows")
        ax.set_title(title)
        return _save(fig, path)


def plot_latency(latencies_ms: Any, percentiles: dict[str, float], path: Path) -> Path:
    """Histogram of single-row inference latencies with p50/p95/p99 markers."""
    with plt.rc_context(STYLE):
        values = np.asarray(latencies_ms)
        fig, ax = plt.subplots(figsize=(7, 3.6))
        upper = np.percentile(values, 99.5)
        ax.hist(values[values <= upper], bins=60, color=SERIES[0])
        top = ax.get_ylim()[1]
        markers = zip(percentiles.items(), ("-", "--", ":"), (0.94, 0.84, 0.74), strict=False)
        for (label, value), style, height in markers:  # staggered labels never overlap
            ax.axvline(value, color=TEXT_2, linestyle=style, linewidth=1)
            ax.text(value, top * height, f" {label} {value:.2f} ms", color=TEXT, fontsize=9)
        ax.set(xlabel="Latency per single-row prediction (ms)", ylabel="Requests")
        ax.set_title("In-process inference latency, local Windows (not Docker / K8s)")
        return _save(fig, path)


def plot_model_evaluation(
    y_true: Any, y_score: Any, threshold: float, name: str, figures_dir: Path
) -> list[Path]:
    """Standard figures for the served model (used by the evaluate stage)."""
    prevalence = float(np.mean(y_true))
    return [
        plot_confusion(
            y_true,
            y_score,
            threshold,
            f"Confusion matrix - {name} (validation, threshold {threshold})",
            figures_dir / "eval_confusion_matrix.png",
        ),
        plot_roc_pr({name: (y_true, y_score)}, figures_dir / "eval_roc_pr.png", prevalence),
        plot_calibration({name: (y_true, y_score)}, figures_dir / "eval_calibration.png"),
    ]
