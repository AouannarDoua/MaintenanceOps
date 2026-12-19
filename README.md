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
| Doua Aouannar | Web application (React frontend + FastAPI backend), ML and MLOps: data, EDA, validation, training, evaluation, tests, DVC, MLflow, Continuous Training, Model Card, Prometheus instrumentation |
| Imane | DevOps & Cloud: CI/CD, E2E tests, SonarQube Cloud, Docker, Terraform, AWS, K3s, deployment, monitoring stack |

## Status

| Phase | Content | Status |
|---|---|---|
| 0 | Requirements analysis and architecture | Done ([docs/PHASE_0_ARCHITECTURE.md](docs/PHASE_0_ARCHITECTURE.md)) |
| 1 | Git, Python 3.12 environment, project structure, dependencies | Done |
| 2 | Dataset download, EDA, data validation, frozen splits (D1 active) | Done ([docs/DATA_CARD.md](docs/DATA_CARD.md)) |
| 3 | Preprocessing pipeline, model comparison, C1 trained on D1 | Done ([docs/MODEL_SELECTION.md](docs/MODEL_SELECTION.md)) |
| 4 | Evaluation (baselines, errors, thresholds, calibration), benchmark, frozen promotion policy | Done ([docs/MODEL_SELECTION.md](docs/MODEL_SELECTION.md) §6-11) |
| 5 | FastAPI backend: prediction, history, statistics, Model Card, performance, health, metrics | Done |
| 6 | Frontend foundation (React, TypeScript, Vite, Tailwind): layout, routing, API client, Dashboard, System Health | Done |
| 7 | Prediction page (schema-driven form, real model score, threshold, warnings) and Prediction History (URL filters, pagination, CSV export) | Done |
| 8 | Model Performance (metrics with bootstrap CIs, confusion matrix, ROC / PR curves, threshold sweep, calibration, model comparison incl. Dummy baselines) and Model Information (Model Card) | Done |
| 9 | Full local integration: smoke test script, accessibility audit, failure modes, persistence, responsive checks | Done ([docs/TESTING.md](docs/TESTING.md)) |
| 10 | DVC: raw data, frozen splits and training set versioned; `dvc.yaml` pipeline (validate, prepare, train, evaluate); local remote; byte-identical reproduction of C1 | Done ([docs/DVC.md](docs/DVC.md)) |
| 11 | MLflow tracking and Model Registry (`candidate` / `champion` aliases); stable C1 registered as v1 champion after a passing smoke test | Done ([docs/MLFLOW.md](docs/MLFLOW.md)) |
| 12 | Continuous Training: change detection, frozen promotion policy v1, release, CT → CD contract, `ct.yml` (enabled once the DevOps infrastructure exists) | Done ([docs/CONTINUOUS_TRAINING.md](docs/CONTINUOUS_TRAINING.md)) |
| 13 | Prometheus metrics completed (failures, rejected fields, model and app identity), PromQL and alert rules for DevOps, Model Card with registry / DVC / MLflow identifiers | Done ([docs/MONITORING.md](docs/MONITORING.md)) |
| 14 | Scenarios A-D run for real (data change, config change, docs-only change, rejected candidate); champion v3 (C2/D2); one-time final evaluation on the test set | Done ([docs/SCENARIOS.md](docs/SCENARIOS.md), [docs/MODEL_CARD.md](docs/MODEL_CARD.md)) |

The web application, ML and MLOps part is complete locally. Docker, CI/CD, AWS, Kubernetes, Prometheus/Grafana/Alertmanager, Playwright E2E and SonarQube Cloud are owned by DevOps and **pending integration**: see [docs/DEVOPS_HANDOFF.md](docs/DEVOPS_HANDOFF.md) §15. Nothing has been deployed to the cloud.

## Data

- **Source**: UCI AI4I 2020 (CC BY 4.0, synthetic), 10,000 rows, 339 failures (3.39%).
- **Features (6)**: `product_type`, `air_temperature`, `process_temperature`, `rotational_speed`,
  `torque`, `tool_wear`. Identifiers (`UDI`, `Product ID`) and failure-mode flags
  (`TWF`, `HDF`, `PWF`, `OSF`, `RNF`, target leakage) are excluded.
- **Frozen stratified splits (seed 42)**: D1 4,900 · reserve 2,100 (D2 = D1 + reserve) ·
  validation 1,500 · test 1,500 (final report only). No overlap between partitions.
- **Active training set**: D2 since scenario A (phase 14); D1 was the training set of phases 2-13.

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

| Validation set (51 failures, threshold 0.5) | F1 macro | Recall (failure) | Average Precision | FN / FP |
|---|---|---|---|---|
| Dummy (always "normal") | 0.491 | 0.000 | 0.034 | 51 / 0 |
| Logistic Regression + physics | 0.568 | 0.765 | 0.341 | 12 / 245 |
| **Random Forest C1 + physics (selected for CT)** | 0.770 | **0.824** | 0.809 | **9** / 56 |
| XGBoost + physics | **0.899** | 0.804 | **0.844** | 10 / **10** |

Recall 95% bootstrap interval of C1: [0.725, 0.922]. With 51 failures, one failure is 0.02
of recall. The test set is never used for selection or promotion.

### Current champion: v3 (C2 = Random Forest `max_depth` 8, trained on D2)

Promoted by the Continuous Training pipeline in scenario B, after a staging smoke test.
Test set evaluated **once**, after the selection was frozen and committed ([docs/SCENARIOS.md](docs/SCENARIOS.md)).

| Threshold 0.5 | F1 macro | Recall (failure) | Precision (failure) | Average Precision | FN / FP |
|---|---|---|---|---|---|
| Validation (selection) | 0.845 | 0.784 | 0.635 | 0.840 | 11 / 23 |
| Test (final, 51 failures) | 0.874 [0.838, 0.911] | 0.961 [0.902, 1.000] | 0.628 | 0.955 | 2 / 29 |

The test results are better than the validation results, but the intervals overlap: with about 50 failures per split, the difference is within sampling variance. It led to no change of model, threshold or policy.

```powershell
python -m ml.compare_models     # LR / RF / XGBoost study (CV on D1 + validation)
python -m ml.prepare_data       # processed train / validation
python -m ml.train              # models/model.joblib + models/metadata.json
python -m ml.evaluate           # reports/metrics/validation.json + eval_*.png
python -m ml.evaluation_study   # baselines, thresholds, calibration, error analysis
python -m ml.benchmark          # latency, memory, cold start (local, in-process)
python -m ml.promotion --help   # apply the frozen promotion_policy.yaml
```

`risk_score` is a model score, not a calibrated probability (C1 over-estimates risk:
mean score 0.15 for a 3.4% failure rate).

## Promotion policy (frozen v1, before scenarios A and B)

A candidate replaces the champion only if **all** checks pass: same validation set and
threshold 0.5; data validation passed; tests passed with coverage >= 90%; F1 macro, recall
and AP >= 0.70; no regression beyond 0.01 (F1 macro), 0.02 (recall: one missed failure)
and 0.025 (AP); artifact <= 25 MB, p95 latency <= 100 ms, peak memory <= 300 MiB, cold
start <= 30 s, training <= 300 s. See [promotion_policy.yaml](promotion_policy.yaml).

## Local benchmark (Windows, in-process, not Docker / K8s)

C1: 144 KB artifact, 164 MiB RSS at rest / 169 MiB peak, cold start 1.6-1.7 s,
single-row latency p50 6.1 ms / p95 7.2 ms / p99 7.9 ms, 100% of one core while predicting.
Container and cluster figures will be measured on the deployed API.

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

## Run the API locally

The API serves a **bundle** (model + metadata + evaluation reports, integrity-checked at startup):

```powershell
python -m ml.evaluate --no-figures   # validation report of the trained model (needs data/ and models/)
python -m ml.package                 # writes bundle/ (git-ignored)
python -m uvicorn app.main:app --port 8000 --no-access-log
```

Then open http://localhost:8000/docs. The prediction history is stored in `var/maintenanceops.db` (SQLite, git-ignored).
`risk_score` is a model score, **not a calibrated probability**. Configuration: [.env.example](.env.example); API contract: [docs/DEVOPS_HANDOFF.md](docs/DEVOPS_HANDOFF.md) §2-4.

## Run the web application locally

Requires Node.js >= 22.22 (tested with Node 24.15, npm 11.12). With the API running on port 8000:

```powershell
cd frontend
npm ci
npm run dev        # http://localhost:5173 (the dev server proxies /api/* to the API)
```

The frontend never contains an API host: it calls the relative path `/api` (`VITE_API_BASE_PATH`).
In development, Vite strips the `/api` prefix and forwards to `API_PROXY_TARGET` (default `http://127.0.0.1:8000`).
See [frontend/.env.example](frontend/.env.example).

| Command (in `frontend/`) | Purpose |
|---|---|
| `npm run lint` / `npm run format:check` | ESLint / Prettier |
| `npm run typecheck` | TypeScript (strict) |
| `npm test` / `npm run test:coverage` | Vitest + Testing Library (API mocked with MSW in tests only) |
| `npm run build` | Production build in `frontend/dist/` (static files) |

## Run the whole application locally

Two terminals, from the repository root (the model bundle must exist: see *Run the API locally*):

```powershell
# 1. API on http://localhost:8000 (Swagger UI: http://localhost:8000/docs)
.\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000 --no-access-log
```

```powershell
# 2. Web application on http://localhost:5173 (proxies /api to the API)
npm --prefix frontend run dev
```

Production build served locally (same proxy rules as the cloud): `npm --prefix frontend run build` then
`npm --prefix frontend run preview` (http://localhost:4173). End-to-end check of the running stack:

```powershell
.\.venv\Scripts\python.exe scripts/smoke_test.py --frontend-url http://localhost:4173 --check-metrics
```

Tests, coverage and the scenarios are described in [docs/TESTING.md](docs/TESTING.md).

## From a fresh clone (no DVC remote yet)

Until the shared S3 DVC remote exists, `dvc pull` has nothing to pull from. The data and the
champion model can be rebuilt **exactly** from the public UCI file: the splits and the training
set are deterministic, and their MD5 is checked against the committed `.dvc` pointers.
Procedure verified on 2026-12-17 in a clean clone: 5/5 data files identical to the pointers,
model SHA-256 identical to champion v3, API smoke test 11/11.

```powershell
git clone https://github.com/AouannarDoua/MaintenanceOps.git
cd MaintenanceOps
git switch develop                         # once the pull requests are merged
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
npm --prefix frontend ci

python -m ml.download_data                 # data/raw/ai4i2020.csv from UCI (CC BY 4.0)
python -m ml.split_data                    # frozen splits (seed 42)
python -m ml.build_training_set --version D2
dvc repro                                  # validate -> prepare -> train -> evaluate
dvc status                                 # data files: "not in cache" is expected without a remote; "modified" is not
python -m ml.package                       # bundle/ for the API
(Get-FileHash models\model.joblib -Algorithm SHA256).Hash   # 4FCF2D3D...2EC499 = champion v3
git restore dvc.lock data                  # only metadata dates and line endings differ: do not commit
```

Then start the API and the web application (*Run the whole application locally*). The rebuilt
bundle is labelled `C2-4fcf2d3d935b` (same artifact as v3, but not fetched from the Model
Registry); the official `v3` release bundle and the MLflow history are described in
[docs/DEVOPS_HANDOFF.md](docs/DEVOPS_HANDOFF.md) §16.

## Reproduce the training pipeline (DVC)

```powershell
.\.venv\Scripts\Activate.ps1
dvc pull          # once a DVC remote is configured (see docs/DVC.md); otherwise see above
dvc repro         # validate -> prepare -> train -> evaluate (only what changed)
dvc metrics show
```

Data never goes to Git: only `.dvc` pointers, `dvc.lock` and small JSON manifests do.
Remote set-up (temporary local remote, future S3) and the data-change procedure: [docs/DVC.md](docs/DVC.md).

## Dependencies

| File | Purpose |
|---|---|
| `requirements.txt` | Serving only (FastAPI image): FastAPI, Uvicorn, Pydantic, SQLAlchemy, scikit-learn, pandas, NumPy, joblib, prometheus-client |
| `requirements-ml.txt` | Training and MLOps: the serving stack plus XGBoost, MLflow, DVC (S3), Matplotlib, Seaborn, psutil |
| `requirements-dev.txt` | Tests and tooling: pytest, pytest-cov, httpx, ruff, Jupyter kernel |

All versions are pinned and verified with Python 3.12.10 (`scripts/check_env.py`).

## Documentation

- [Phase 0 — analysis and architecture](docs/PHASE_0_ARCHITECTURE.md)
- [Data card — source, license, quality, splits](docs/DATA_CARD.md)
- [Model selection — comparison and decision](docs/MODEL_SELECTION.md)
- [DevOps handoff (contract with the DevOps & Cloud part)](docs/DEVOPS_HANDOFF.md)
- [Model card — champion v3, validation and final test results](docs/MODEL_CARD.md)
- [Testing — commands, coverage, isolation of real artifacts](docs/TESTING.md)
- [DVC — data versioning and pipeline](docs/DVC.md)
- [MLflow — tracking and Model Registry](docs/MLFLOW.md)
- [Continuous Training — triggers, promotion, CT → CD contract](docs/CONTINUOUS_TRAINING.md)
- [Monitoring — Prometheus metrics, PromQL, proposed alert rules](docs/MONITORING.md)
- [Scenarios A-D and final test evaluation](docs/SCENARIOS.md)
- [Final report (French) — web application, ML and MLOps part](docs/RAPPORT_FINAL.md)
- [Evidence index](docs/evidence/README.md)
- [Commit ID map — old and current IDs after the history rewrite of 2026-12-19](docs/COMMIT_MAP.md)
