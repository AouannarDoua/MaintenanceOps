"""Shared pytest fixtures for the MaintenanceOps test suite.

Unit tests never depend on the real dataset: they use a small synthetic frame with the
exact raw UCI schema, generated deterministically. Tests that check the real frozen
artifacts skip themselves when the data has not been pulled (e.g. CI without DVC).
"""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from ml.features import RAW_COLUMNS

REPO_ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def repo_root() -> Path:
    """Absolute path of the repository root."""
    return REPO_ROOT


def make_raw_frame(n_rows: int = 1000, failure_rate: float = 0.1, seed: int = 0) -> pd.DataFrame:
    """Synthetic frame with the raw UCI schema and physically plausible values."""
    rng = np.random.default_rng(seed)
    product_type = rng.choice(["L", "M", "H"], size=n_rows, p=[0.6, 0.3, 0.1])
    air = np.round(rng.normal(300.0, 2.0, n_rows), 1)
    target = (rng.random(n_rows) < failure_rate).astype(int)
    target[:2] = [0, 1]  # both classes always present
    modes = np.zeros((n_rows, 5), dtype=int)
    modes[target == 1, 1] = 1  # every failure flagged as HDF
    frame = pd.DataFrame(
        {
            "UDI": np.arange(1, n_rows + 1),
            "Product ID": [f"{t}{10000 + i}" for i, t in enumerate(product_type)],
            "Type": product_type,
            "Air temperature [K]": air,
            "Process temperature [K]": np.round(air + 10.0 + rng.normal(0, 1.0, n_rows), 1),
            "Rotational speed [rpm]": rng.integers(1200, 2800, n_rows),
            "Torque [Nm]": np.round(rng.uniform(5.0, 75.0, n_rows), 1),
            "Tool wear [min]": rng.integers(0, 250, n_rows),
            "Machine failure": target,
        }
    )
    for i, name in enumerate(("TWF", "HDF", "PWF", "OSF", "RNF")):
        frame[name] = modes[:, i]
    return frame[list(RAW_COLUMNS)]


def make_workspace(root: Path) -> dict[str, Path]:
    """Prepared train/validation CSVs, a D1 manifest and a fast params.yaml (15 trees)."""
    import yaml

    from ml.io_utils import write_json
    from ml.prepare_data import clean_raw, write_csv

    frame = clean_raw(make_raw_frame(n_rows=800, seed=11))
    write_csv(frame.iloc[:600], root / "train.csv")
    write_csv(frame.iloc[600:], root / "validation.csv")
    write_json(root / "manifest.json", {"dataset_version": "D1", "sha256": "abc", "rows": 600})
    params = yaml.safe_load((REPO_ROOT / "params.yaml").read_text(encoding="utf-8"))
    params["model"]["n_estimators"] = 15
    (root / "params.yaml").write_text(yaml.safe_dump(params), encoding="utf-8")
    return {
        "root": root,
        "train": root / "train.csv",
        "validation": root / "validation.csv",
        "params": root / "params.yaml",
    }


@pytest.fixture
def workspace(tmp_path: Path) -> dict[str, Path]:
    """A fresh :func:`make_workspace` in the test's temporary directory."""
    return make_workspace(tmp_path)


def run_train(ws: dict[str, Path], output: str = "models") -> dict:
    """Train on the workspace data into ``ws['root'] / output``."""
    from ml import train

    return train.train(
        train_csv=ws["train"],
        manifest_path=ws["root"] / "manifest.json",
        output_dir=ws["root"] / output,
        params_path=ws["params"],
        repo_root=ws["root"],
    )


@pytest.fixture
def trained(workspace: dict[str, Path]) -> dict[str, Path]:
    """The workspace plus a trained model in ``models/``."""
    run_train(workspace)
    return {**workspace, "models": workspace["root"] / "models"}


@pytest.fixture
def raw_frame() -> pd.DataFrame:
    """A valid synthetic raw frame (1,000 rows, ~10% failures)."""
    return make_raw_frame()


@pytest.fixture
def raw_csv(tmp_path: Path, raw_frame: pd.DataFrame) -> Path:
    """The synthetic raw frame written to a temporary CSV."""
    path = tmp_path / "raw" / "ai4i2020.csv"
    path.parent.mkdir(parents=True)
    raw_frame.to_csv(path, index=False)
    return path
