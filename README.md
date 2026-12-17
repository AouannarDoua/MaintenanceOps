# MaintenanceOps

**Intelligent Predictive Maintenance Platform with Automated DevOps & MLOps Pipeline**

MaintenanceOps predicts the failure risk of an industrial machine from its operating
parameters (product type, air and process temperature, rotational speed, torque, tool wear)
and returns the predicted class, an estimated failure risk score and the version of the model
that produced it.

> **Academic prototype.** The model is trained on the synthetic
> [AI4I 2020 Predictive Maintenance Dataset](https://archive.ics.uci.edu/dataset/601/ai4i+2020+predictive+maintenance+dataset)
> (UCI, CC BY 4.0, DOI [10.24432/C5HS5C](https://doi.org/10.24432/C5HS5C)).
> It is **not** a validated industrial system and must not drive real maintenance decisions.

Final-year AI engineering project, ENIAD Berkane:

| Member | Scope |
|---|---|
| Doua Aouannar | ML & MLOps: data, EDA, validation, training, FastAPI backend, tests, DVC, MLflow, Continuous Training, Model Card, Prometheus instrumentation |
| Imane | DevOps & Cloud: frontend, E2E tests, Docker, CI/CD, SonarQube Cloud, Terraform, AWS, K3s, monitoring stack |

## Status

| Phase | Content | Status |
|---|---|---|
| 0 | Requirements analysis and architecture | Done ([docs/PHASE_0_ARCHITECTURE.md](docs/PHASE_0_ARCHITECTURE.md)) |
| 1 | Git, Python 3.12 environment, project structure, dependencies | Done |
| 2 | Dataset download, EDA, data validation, frozen splits (D1 active) | Done ([docs/DATA_CARD.md](docs/DATA_CARD.md)) |
| 3 | Preprocessing pipeline, model comparison, C1 trained on D1 | Done ([docs/MODEL_SELECTION.md](docs/MODEL_SELECTION.md)) |
| 4+ | Evaluation & benchmark, API, tests, DVC, MLflow, CT, monitoring | Planned |

## Data

- **Source**: UCI AI4I 2020 (CC BY 4.0, synthetic), 10,000 rows, 339 failures (3.39%).
- **Features (6)**: `product_type`, `air_temperature`, `process_temperature`, `rotational_speed`,
  `torque`, `tool_wear`. Identifiers (`UDI`, `Product ID`) and failure-mode flags
  (`TWF`, `HDF`, `PWF`, `OSF`, `RNF`, target leakage) are excluded.
- **Frozen stratified splits (seed 42)**: D1 4,900 · reserve 2,100 (D2 = D1 + reserve) ·
  validation 1,500 · test 1,500 (final report only). No overlap between partitions.
- **Active training set**: D1. D2 is built only for Continuous Training scenario A.

```powershell
python -m ml.download_data
python -m ml.split_data
python -m ml.build_training_set --version D1
python -m ml.validate_data --stage all
```

Exploratory analysis: [notebooks/01_eda.ipynb](notebooks/01_eda.ipynb), figures in `reports/figures/`.

## Model

One scikit-learn `Pipeline` saved as one joblib artifact: physics features (`temp_diff`,
`power_w`, `strain`) -> `ColumnTransformer` (scaling + one-hot `product_type`) -> classifier.

| Validation set (51 failures) | F1 macro | Recall (failure) | Average Precision |
|---|---|---|---|
| Logistic Regression (baseline) | 0.538 | 0.706 | 0.318 |
| **Random Forest C1 + physics (selected for CT)** | 0.770 | **0.824** | 0.809 |
| XGBoost + physics | **0.899** | 0.804 | **0.844** |

```powershell
python -m ml.compare_models   # LR / RF / XGBoost study (CV on D1 + validation)
python -m ml.prepare_data     # processed train / validation
python -m ml.train            # models/model.joblib + models/metadata.json
```

`failure_probability` is a risk score, not a calibrated probability.

## Quick start (Windows PowerShell)

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements-dev.txt
python scripts/check_env.py
python -m pytest
```

On Linux/macOS, activate with `source .venv/bin/activate`.

## Dependencies

| File | Purpose |
|---|---|
| `requirements.txt` | Serving only (FastAPI image): FastAPI, Uvicorn, Pydantic, scikit-learn, pandas, NumPy, joblib, prometheus-client |
| `requirements-ml.txt` | Training and MLOps: the serving stack plus XGBoost, MLflow, DVC (S3), Matplotlib, Seaborn, psutil |
| `requirements-dev.txt` | Tests and tooling: pytest, pytest-cov, httpx, ruff, Jupyter kernel |

All versions are pinned and verified with Python 3.12.10 (`scripts/check_env.py`).

## Documentation

- [Phase 0 — analysis and architecture](docs/PHASE_0_ARCHITECTURE.md)
- [Data card — source, license, quality, splits](docs/DATA_CARD.md)
- [Model selection — comparison and decision](docs/MODEL_SELECTION.md)
- [DevOps handoff (contract with the DevOps & Cloud part)](docs/DEVOPS_HANDOFF.md)
