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
| 2+ | Data, EDA, training, API, tests, DVC, MLflow, CT, monitoring | Planned |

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
- [DevOps handoff (contract with the DevOps & Cloud part)](docs/DEVOPS_HANDOFF.md)
