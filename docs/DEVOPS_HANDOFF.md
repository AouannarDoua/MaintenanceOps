# DevOps Handoff — contrat d'intégration ML & MLOps ↔ DevOps & Cloud

> **Auteure** : Doua (ML & MLOps) · **Destinataire** : Imane (DevOps & Cloud)
> **Version** : 0.1 (phase 1, 2026-12-16), document **vivant** mis à jour à chaque phase.

Ce document permet à Imane de commencer sa partie **sans attendre** la fin de la partie ML. Chaque section est marquée :

| Marqueur | Sens |
|---|---|
| ✅ **Stable** | Décidé, Imane peut construire dessus |
| 🟡 **Provisoire** | Forme décidée ; valeurs ou détails confirmés plus tard (phase indiquée) |
| ⏳ **À venir** | Pas encore produit |

Toute modification d'un élément ✅ sera signalée explicitement dans le journal des changements (§15).

---

## 1. Architecture globale ✅

Voir les schémas de [PHASE_0_ARCHITECTURE.md](PHASE_0_ARCHITECTURE.md) (§5, §6 et §7).

Résumé : le frontend (Imane) appelle l'API FastAPI (Doua). L'API sert un modèle scikit-learn **embarqué dans l'image Docker** et expose `/metrics`, que Prometheus (Imane) collecte. Le workflow CT (Doua) entraîne, évalue et enregistre le modèle dans MLflow, puis appelle le CD (Imane) **uniquement** si le candidat est accepté.

## 2. Exécution de l'API 🟡 (code disponible en phase 5)

| Élément | Valeur |
|---|---|
| Python | **3.12** (image de base recommandée : `python:3.12-slim`) |
| Dépendances de l'image | `requirements.txt` **uniquement** (sans DVC, MLflow, XGBoost ni outils de test) |
| Commande | `uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1` |
| Port | **8000** (TCP) |
| Workers | **1 par conteneur** ; on monte en charge avec des réplicas K8s, car `prometheus_client` ne gère pas le multi-workers sans configuration spéciale |
| Utilisateur | Non-root recommandé ; l'application n'écrit rien sur le disque |
| Répertoire de travail | La racine du dépôt copiée dans l'image (`/app`) |

### Variables d'environnement

| Variable | Défaut | Rôle |
|---|---|---|
| `APP_ENV` | `development` | `development` ou `production` |
| `LOG_LEVEL` | `INFO` | Niveau des logs (JSON structurés sur stdout) |
| `MODEL_DIR` | `models` | Dossier contenant `model.joblib` et `metadata.json` |
| `CORS_ALLOWED_ORIGINS` | `http://localhost:3000` | Origines du frontend autorisées, séparées par des virgules. **Imane : me donner l'URL finale du frontend** |

Le modèle est **immuable dans l'image** : `MODEL_DIR/model.joblib` et `MODEL_DIR/metadata.json` (chemin conseillé dans l'image : `/app/models/`). Aucun téléchargement de modèle au démarrage.

### Contenu obligatoire de l'image ✅ (fixé en phase 3)

| À copier | Pourquoi |
|---|---|
| `app/` | Code de l'API |
| `ml/` (package complet, au minimum `__init__.py`, `features.py`, `preprocess.py`) | L'artefact joblib contient la classe `ml.preprocess.PhysicsFeatures` : **sans `ml/`, le modèle ne se charge pas** (`ModuleNotFoundError`) |
| `models/model.joblib` + `models/metadata.json` | Modèle servi et ses métadonnées |
| `requirements.txt` | Les versions doivent être **identiques** à celles de l'entraînement : `metadata.json` → `library_versions` (scikit-learn 1.10.0, numpy 2.5.5, pandas 3.1.2, joblib 1.6.0) |

À exclure (`.dockerignore`) : `.venv/`, `data/`, `notebooks/`, `reports/`, `tests/`, `.git/`, `mlruns/`, `.env`.

Artefact C1 actuel (phase 3, avant promotion) : 144 Ko. Les mesures de mémoire et de latence viendront en phase 4.

## 3. Routes API ✅

| Méthode | Route | Rôle | Codes |
|---|---|---|---|
| GET | `/health` | Liveness : le processus répond | 200 |
| GET | `/ready` | Readiness : modèle chargé et utilisable | 200 / 503 |
| POST | `/predict` | Prédiction | 200 / 422 / 500 |
| GET | `/model-card` | Métadonnées du modèle **réellement servi** | 200 / 503 |
| GET | `/metrics` | Métriques Prometheus (format texte) | 200 |
| GET | `/docs` | Swagger UI | 200 |

## 4. Contrats JSON 🟡 (champs stables ; messages d'erreur finalisés en phase 5)

### `POST /predict` — requête

```json
{
  "product_type": "M",
  "air_temperature": 300.0,
  "process_temperature": 310.0,
  "rotational_speed": 1500,
  "torque": 40.0,
  "tool_wear": 100
}
```

| Champ | Type | Contrainte ✅ (fixée en phase 2, source : `ml/features.py`) | Plage observée dans les données |
|---|---|---|---|
| `product_type` | string | `"L"`, `"M"` ou `"H"` | L 60 %, M 30 %, H 10 % |
| `air_temperature` | number (K) | 250 ≤ x ≤ 350 | 295,3 – 304,5 |
| `process_temperature` | number (K) | 250 ≤ x ≤ 400 **et** ≥ `air_temperature` | 305,7 – 313,8 |
| `rotational_speed` | number (rpm) | 1 ≤ x ≤ 5 000 | 1 168 – 2 886 |
| `torque` | number (Nm) | 0 ≤ x ≤ 150 | 3,8 – 76,6 |
| `tool_wear` | number (min) | 0 ≤ x ≤ 500 | 0 – 253 |

- Les champs supplémentaires sont **refusés**. Les valeurs `NaN` et `Infinity` sont refusées.
- Les entiers sont acceptés pour les champs numériques (`1500` comme `1500.0`).
- Côté frontend, Imane peut reprendre ces bornes pour une validation immédiate. **L'API reste la référence.**
- Les bornes rejettent les valeurs physiquement impossibles. Pour une valeur hors de la plage observée mais dans les bornes, la prédiction est une **extrapolation**. Le frontend peut l'afficher comme un avertissement (proposition à discuter).

### `POST /predict` — réponse 200

```json
{
  "prediction": 0,
  "label": "normal",
  "failure_probability": 0.08,
  "model_version": "v1"
}
```

Les valeurs ci-dessus sont **illustratives**. `label` vaut `"normal"` ou `"failure_risk"`. `failure_probability` est un **score de risque estimé** dans [0, 1], qui n'est pas une probabilité calibrée. Le frontend doit l'afficher comme tel, avec la mention « prototype académique, données synthétiques ».

### Réponse d'erreur 4xx (forme provisoire)

```json
{
  "error": "validation_error",
  "message": "Invalid input. Fix the fields listed in 'details' and retry.",
  "details": [
    {"field": "product_type", "issue": "must be one of L, M, H", "received": "X"}
  ]
}
```

### `GET /model-card` — forme

```json
{
  "model_version": "v1",
  "architecture": "RandomForestClassifier",
  "config": "C1",
  "params": {"n_estimators": 100, "max_depth": 5},
  "dataset_version": "D1",
  "dvc_hash": "<full hash>",
  "git_commit": "<full 40-char sha>",
  "mlflow_run_id": "<full run id>",
  "metrics": {"f1_macro": 0.0, "recall_failure": 0.0, "average_precision": 0.0},
  "training_duration_seconds": 0.0,
  "training_date": "<ISO 8601>"
}
```

Les valeurs ci-dessus sont des **exemples de forme** ; les valeurs réelles proviennent de `metadata.json`. Garantie : `model_version` de `/model-card` est **toujours identique** à celle de `/predict`, car les deux routes lisent le même objet chargé en mémoire.

Un fichier d'exemples de requêtes valides et invalides sera fourni dans `examples/` (phase 5).

## 5. Sondes Kubernetes 🟡

```yaml
livenessProbe:
  httpGet: { path: /health, port: 8000 }
  initialDelaySeconds: 10
  periodSeconds: 15
  failureThreshold: 3
readinessProbe:
  httpGet: { path: /ready, port: 8000 }
  initialDelaySeconds: 5
  periodSeconds: 10
  failureThreshold: 3
```

Les délais seront ajustés sur le temps de démarrage **mesuré** (phase 4).

## 6. Ressources CPU / mémoire 🟡 (mesures réelles en phase 4)

Estimation **provisoire, non mesurée** :

```yaml
resources:
  requests: { cpu: 100m, memory: 256Mi }
  limits:   { cpu: 500m, memory: 512Mi }
```

Ces valeurs seront remplacées par des valeurs dérivées des mesures du benchmark : mémoire au repos et en inférence, latences p50 et p95.

## 7. Tests et couverture ✅ (commandes) / ⏳ (suites complètes en phase 6)

```bash
python -m pip install -r requirements-dev.txt
python -m ruff check .
python -m ruff format --check .
python -m pytest --cov --cov-report=xml --cov-report=term
python scripts/check_env.py   # functional environment check
```

- `coverage.xml` est produit **à la racine** avec des chemins **relatifs** (`relative_files = true` dans `pyproject.toml`).
- Pour SonarQube Cloud : `sonar.python.coverage.reportPaths=coverage.xml`, `sonar.sources=app,ml,scripts`, `sonar.tests=tests`, `sonar.python.version=3.12`.
- Les tests d'intégration auront besoin d'un **petit modèle de test** généré par une fixture. Ils n'exigeront ni DVC, ni S3, ni MLflow distant.

## 8. Besoins AWS S3 et IAM 🟡 (région **eu-west-3**)

| Ressource | Usage | Accès CT (Doua) | Accès CD (Imane) |
|---|---|---|---|
| Bucket `…-dvc` (ou préfixe `dvc/`) | Remote DVC (données) | Lecture + écriture | Aucun |
| Préfixe `mlflow-artifacts/` | Artefacts MLflow | Lecture + écriture | Lecture |
| Préfixe `releases/vN/` | Bundles des modèles **acceptés** | Écriture | **Lecture seule** |

- **Authentification CI : GitHub Actions OIDC** (`aws-actions/configure-aws-credentials`, `permissions: id-token: write`). Le trust est limité au dépôt et à la branche `main` (`token.actions.githubusercontent.com:sub = repo:<owner>/MaintenanceOps:ref:refs/heads/main`). **Aucune clé d'accès** n'est stockée dans GitHub.
- Deux rôles à privilèges minimaux : `maintenanceops-ct` et `maintenanceops-cd`.
- Bucket : chiffrement SSE-S3, blocage de l'accès public, versioning activé (protection des releases).
- Volume des données **mesuré** en phase 2 : 1,10 Mo au total (1 096 378 octets : fichier brut de 0,52 Mo, quatre partitions, D1 et manifestes). Les artefacts de modèle seront mesurés en phase 4. Total attendu : quelques dizaines de Mo.
- **En attente** : le nom du compte GitHub propriétaire (nécessaire au trust OIDC).

## 9. Besoins MLflow 🟡 (MLflow sur K3s, provisoire)

| Élément | Besoin |
|---|---|
| Version du serveur | **mlflow 3.18.1** (même version que le client épinglé) |
| Backend store | SQLite sur volume persistant (PVC), compatible Model Registry |
| Artefacts | S3 `s3://<bucket>/mlflow-artifacts/` (option `--artifacts-destination`, mode proxy) |
| Accès | HTTPS + authentification (MLflow basic-auth ou ingress avec auth) ; **jamais exposé sans auth** |
| Secrets CI | `MLFLOW_TRACKING_URI` (variable GitHub), `MLFLOW_TRACKING_USERNAME` et `MLFLOW_TRACKING_PASSWORD` (secrets GitHub) |
| Ressources indicatives | ~0,25 vCPU, 512 Mo de RAM (estimation non mesurée) |

Modèle enregistré : `maintenanceops-failure-classifier`. Alias utilisés : `candidate` (accepté, pas encore déployé) et `champion` (déployé et validé par les smoke tests).

## 10. Contrat CT → CD 🟡 (implémentation en phase 9)

- Le CD d'Imane est un **reusable workflow** (`on: workflow_call`). Le CT l'appelle uniquement si `promotion_status == accepted`.
- **Entrées** : `model_version` (ex. `v3`), `mlflow_run_id`, `bundle_s3_uri`, `bundle_sha256`, `git_sha` (40 caractères).
- **Sorties** : `image_digest`, `deploy_status`.
- **Le CD doit** :
  1. Vérifier le sha256 du bundle.
  2. Vérifier le tag MLflow `promotion_status=accepted`.
  3. Construire l'image tag `model-vN-<sha7>`.
  4. Déployer.
  5. Exécuter `scripts/smoke_test.py --expected-version vN`.
  6. Faire un rollback en cas d'échec.
- `concurrency: production-deploy` est partagé par tous les jobs de déploiement.
- Si un commit ne modifie que du code applicatif, le CI/CD d'Imane construit l'image avec le bundle du **champion** actuel, **jamais** avec « latest ».

## 11. Métriques Prometheus 🟡 (instrumentation complète en phase 11)

| Métrique | Type | Labels (faible cardinalité) |
|---|---|---|
| `http_requests_total` | Counter | `method`, `route`, `status_code` |
| `http_request_duration_seconds` | Histogram | `method`, `route` |
| `predictions_total` | Counter | `model_version`, `label` |
| `prediction_duration_seconds` | Histogram | `model_version` |
| `invalid_predictions_total` | Counter | `reason` |
| `prediction_errors_total` | Counter | `error_type` |
| `model_info` | Gauge (= 1) | `model_version`, `architecture`, `config`, `dataset_version` |

Les entrées brutes des utilisateurs ne sont **jamais** collectées. Les rejets de validation Pydantic sont comptés même s'ils se produisent avant la fonction de prédiction.

Alerte prévue :

```promql
sum(increase(invalid_predictions_total[1m])) >= 5
```

La règle Alertmanager complète et la procédure de test seront fournies en phase 11.

## 12. Smoke tests ⏳ (phase 9)

`scripts/smoke_test.py --base-url <url> --expected-version vN` vérifie :
- `/health` → 200 ;
- `/ready` → 200 ;
- `/predict` valide → 200, avec `model_version == vN` ;
- `/predict` invalide → 4xx, puis une requête valide → 200 ;
- `/model-card` → `model_version == vN`.

Code de sortie différent de 0 en cas d'échec.

## 13. Rollback ⏳ (phase 9)

En cas d'échec des smoke tests : `kubectl rollout undo` (Imane). L'alias `champion` **n'est pas modifié**, donc le modèle stable précédent reste la référence pour les comparaisons et les reconstructions d'image.

## 14. Traçabilité ✅

Une livraison relie : la version du modèle (`vN`), le commit Git (40 caractères), le run MLflow, le hash DVC des données, le tag et le **digest** de l'image Docker.

Le digest est enregistré comme tag de la version MLflow et comme annotation du Deployment K8s. Il ne figure pas dans `metadata.json`, car il n'est connu qu'après la construction de l'image.

## 15. Journal des changements

| Date | Version | Changement |
|---|---|---|
| 2026-12-16 | 0.1 | Création : contrats d'API, exécution, variables, S3/IAM, MLflow, CT→CD, métriques (provisoires) |
| 2026-12-17 | 0.3 | Phase 3 : contenu obligatoire de l'image Docker (§2, `ml/` requis pour charger le modèle), taille de l'artefact C1 |
| 2026-12-17 | 0.2 | Phase 2 : bornes d'entrée de `/predict` fixées (§4) ; données décrites dans [DATA_CARD.md](DATA_CARD.md) ; volume DVC/S3 mesuré (§8) |
