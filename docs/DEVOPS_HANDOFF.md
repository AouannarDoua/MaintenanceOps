# DevOps Handoff — contrat d'intégration ML & MLOps ↔ DevOps & Cloud

> **Auteure** : Doua (application web, ML & MLOps) · **Destinataire** : Imane (DevOps & Cloud)
> **Version** : 0.17 (correction du CI et ordre des pull requests, 2026-12-19), document **vivant** mis à jour à chaque phase.
>
> **Répartition révisée le 2026-12-17** : Doua réalise toute l'application web (frontend React + backend FastAPI), le ML et le MLOps. Imane réalise le DevOps & Cloud (CI/CD, Playwright, SonarQube Cloud, Docker, registre, Terraform/AWS, K3s, déploiement, smoke tests en pipeline, rollback, Prometheus/Grafana/Alertmanager). Ce document décrit **ce dont l'application a besoin** ; l'infrastructure reste entièrement à Imane.

Ce document permet à Imane de commencer sa partie **sans attendre** la fin de la partie ML. Chaque section est marquée :

| Marqueur | Sens |
|---|---|
| ✅ **Stable** | Décidé, Imane peut construire dessus |
| 🟡 **Provisoire** | Forme décidée ; valeurs ou détails confirmés plus tard (phase indiquée) |
| ⏳ **À venir** | Pas encore produit |

Toute modification d'un élément ✅ sera signalée explicitement dans le journal des changements (§18).

**Par où commencer (Imane)** : 1) corriger la garde du CI (§17.1), premier point bloquant ; 2) suivre l'ordre des pull requests (§17.3) ; 3) prendre les intégrations dans la liste du §15 ; 4) récupérer les données, le bundle v3 et MLflow (§16).

---

## 1. Architecture globale ✅

Voir les schémas de [PHASE_0_ARCHITECTURE.md](PHASE_0_ARCHITECTURE.md) (§5, §6 et §7).

Résumé : le frontend React (Doua) appelle l'API FastAPI (Doua) par le chemin **relatif** `/api`. L'API sert un modèle scikit-learn **embarqué dans l'image Docker** et expose `/metrics`, que Prometheus (Imane) collecte. Le workflow CT (Doua) entraîne, évalue et enregistre le modèle dans MLflow, puis appelle le CD (Imane) **uniquement** si le candidat est accepté.

### Frontend et reverse proxy 🟡 (frontend livré en phases 6 à 9)

```text
navigateur ──> https://<hôte>/            fichiers statiques du frontend (build Vite)
           └─> https://<hôte>/api/<route>  ──(préfixe /api retiré)──> service API :8000 /<route>
```

- Le frontend n'a **aucune URL d'API codée en dur** : il appelle `/api/...` (variable de build `VITE_API_BASE_PATH`, défaut `/api`).
- Frontend et API partagent donc la **même origine** : CORS est inutile en production (`CORS_ALLOWED_ORIGINS` vide).
- Le reverse proxy (nginx du conteneur frontend **ou** ingress K3s, au choix d'Imane) doit **retirer le préfixe** `/api` avant de transmettre à l'API. En local, c'est le proxy de développement de Vite qui le fait.
- `/health`, `/ready` et `/metrics` restent accessibles **à la racine du service API**, pour les sondes et Prometheus, sans passer par le frontend.

#### Build du frontend ✅ (phase 6)

| Élément | Valeur |
|---|---|
| Dossier | `frontend/` |
| Node.js | >= 22.22 (testé : Node 24.15, npm 11.12) ; installation **reproductible** : `npm ci` (lockfile versionné) |
| Build | `npm run build` → fichiers **statiques** dans `frontend/dist/` (`index.html` + `assets/` hachés) |
| Variable de build | `VITE_API_BASE_PATH` (défaut `/api`) : lue **au build**, pas à l'exécution |
| Serveur | n'importe quel serveur statique (nginx recommandé) ; **aucun processus Node en production** |
| Routage SPA | toute URL inconnue doit renvoyer `index.html` (ex. nginx : `try_files $uri /index.html;`) ; routes : `/`, `/predict`, `/history`, `/performance`, `/model`, `/system` |
| Cache | `assets/*` : immuables (nom haché), cache long ; `index.html` : `no-cache` |
| Proxy | `location /api/ { proxy_pass http://<service-api>:8000/; }` (le `/` final retire le préfixe) |
| Contrôles CI suggérés | `npm ci`, `npm run lint`, `npm run format:check`, `npm run typecheck`, `npm run test:coverage`, `npm run build` |

`API_PROXY_TARGET` n'est utilisé **que** par le serveur de développement Vite ; il ne sert pas en production.

## 2. Exécution de l'API ✅ (phase 5)

| Élément | Valeur |
|---|---|
| Python | **3.12** (image de base recommandée : `python:3.12-slim`) |
| Dépendances de l'image | `requirements.txt` **uniquement** (sans DVC, MLflow, XGBoost ni outils de test) |
| Commande | `uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1 --no-access-log` (l'application écrit elle-même un log d'accès JSON par requête, avec `request_id`) |
| Port | **8000** (TCP) |
| Workers | **1 par conteneur** ; on monte en charge avec des réplicas K8s (voir §6, justifié par les mesures de la phase 4) |
| Utilisateur | Non-root recommandé. Seule écriture disque : l'historique SQLite (`./var/` par défaut, voir « Historique des prédictions ») |
| Répertoire de travail | La racine du dépôt copiée dans l'image (`/app`) |

### Variables d'environnement

| Variable | Défaut | Rôle |
|---|---|---|
| `APP_ENV` | `development` | `development`, `test`, `staging` ou `production` (affiché dans `/system/info`) |
| `LOG_LEVEL` | `INFO` | Niveau des logs (JSON structurés sur stdout, un objet par ligne) |
| `MODEL_DIR` | `bundle` | Dossier du **bundle** du modèle (voir ci-dessous). Chemin conseillé dans l'image : `/app/bundle` |
| `DATABASE_URL` | `sqlite:///./var/maintenanceops.db` | Historique des prédictions (URL SQLAlchemy). **Secret** si elle contient un mot de passe |
| `CORS_ALLOWED_ORIGINS` | vide | Vide = CORS désactivé (même origine via le proxy). À renseigner seulement si le frontend est servi depuis une autre origine |
| `APP_ROOT_PATH` | vide | Préfixe ajouté par le proxy (ex. `/api`). N'affecte que `/docs` et l'OpenAPI ; les routes restent à la racine |
| `APP_GIT_SHA` | non définie | Commit de l'image, injecté par la CI au build (affiché dans `/system/info`) |
| `APP_VERSION` | `0.1.0` | Version de l'application (OpenAPI, `/system/info`) |
| `OMP_NUM_THREADS`, `OPENBLAS_NUM_THREADS`, `MKL_NUM_THREADS` | non définies | **À fixer à `1` dans le Deployment.** Sans elles, numpy/scikit-learn créent des pools de threads de la taille de l'**hôte** (24 threads mesurés sur le PC de dev), sans tenir compte de la limite CPU du conteneur. Précaution : le gain de latence n'a **pas** été démontré localement (§6) |

Le modèle est **immuable dans l'image**, sous la forme d'un **bundle** produit par `python -m ml.package` (aucun téléchargement au démarrage) :

| Fichier du bundle | Contenu |
|---|---|
| `model.joblib` | Pipeline entraîné (copie identique octet pour octet) |
| `metadata.json` | Métadonnées d'entraînement (source de la Model Card) |
| `evaluation.json` | Rapport de validation **de cet artefact** (métriques, IC, courbes ROC/PR, calibration) |
| `selection.json` | Preuves de sélection (comparaison phase 3, étude phase 4) |
| `input_profile.json` | Plages observées des entrées dans le jeu d'entraînement |
| `promotion_policy.json` | Politique de promotion figée v1 |
| `manifest.json` | SHA-256 et taille de chaque fichier ci-dessus |

Au démarrage, l'API **vérifie le SHA-256 de chaque fichier** contre `manifest.json`, puis la cohérence modèle / métadonnées / évaluation, avant de charger le modèle. Si une vérification échoue, l'API démarre quand même (`/health` = 200), mais `/ready` répond **503** avec la raison et les routes du modèle répondent 503 : Kubernetes n'envoie alors aucun trafic au pod. Taille mesurée du bundle C1 : **≈ 214 Ko**.

### Historique des prédictions (état) ✅ — **impact sur le déploiement**

Chaque prédiction valide est enregistrée (entrées, score, décision, version du modèle, latence). **L'API n'est donc plus sans état.** Deux options, au choix d'Imane :

| Option | Configuration | Contraintes |
|---|---|---|
| **A. SQLite (défaut, le plus simple)** | Volume persistant (PVC `ReadWriteOnce`, 1 Gi largement suffisant) monté sur `/app/var` | **1 seul réplica** et stratégie `Recreate` (deux pods ne doivent jamais écrire le même fichier SQLite pendant un rolling update) |
| **B. PostgreSQL** | `DATABASE_URL=postgresql+psycopg://...` depuis un Secret K8s | Plusieurs réplicas possibles. Il faudra **ajouter le pilote** `psycopg[binary]` à `requirements.txt` : me prévenir, je l'ajoute et je teste |

- Le schéma (table `predictions`) est créé automatiquement au démarrage s'il n'existe pas.
- Si l'écriture de l'historique échoue, la prédiction est **quand même renvoyée** (`"stored": false`) et le compteur `prediction_storage_failures_total` augmente.
- La disponibilité de la base n'entre **pas** dans `/ready` (elle est visible dans `/system/info`), pour ne pas retirer du trafic un pod qui sait encore prédire.

### Contenu obligatoire de l'image ✅ (fixé en phase 3)

| À copier | Pourquoi |
|---|---|
| `app/` | Code de l'API |
| `ml/` (package complet, au minimum `__init__.py`, `features.py`, `preprocess.py`) | L'artefact joblib contient la classe `ml.preprocess.PhysicsFeatures` : **sans `ml/`, le modèle ne se charge pas** (`ModuleNotFoundError`) |
| `bundle/` (7 fichiers, produit par `python -m ml.package`) | Modèle servi, métadonnées et rapports servis par l'API |
| `requirements.txt` | Les versions doivent être **identiques** à celles de l'entraînement : `metadata.json` → `library_versions` (scikit-learn 1.10.0, numpy 2.5.5, pandas 3.1.2, joblib 1.6.0) |

À exclure (`.dockerignore`) : `.venv/`, `data/`, `models/`, `notebooks/`, `reports/`, `tests/`, `.git/`, `mlruns/`, `var/`, `frontend/`, `.env`. **Ne pas exclure `bundle/`.**

### Dépendances nécessaires à l'inférence ✅ (vérifiées en phase 4)

| Nécessaire (`requirements.txt`) | **Pas** nécessaire dans l'image |
|---|---|
| `scikit-learn==1.10.0` (tire `scipy`, `threadpoolctl`), `numpy==2.5.5`, `pandas==3.1.2`, `joblib==1.6.0` : chargement et exécution du pipeline | `xgboost` (le modèle servi est une RandomForest) |
| `fastapi`, `uvicorn`, `pydantic`, `pydantic-settings` : API ; `sqlalchemy` : historique | `mlflow`, `dvc` (le modèle est copié dans l'image au build) ; `PyYAML` (la politique est fournie en JSON dans le bundle) |
| `prometheus-client` : `/metrics` | `matplotlib`, `psutil` (rapports et benchmark uniquement), `pytest`, `ruff` |

Le package `ml/` importe seulement numpy, pandas et scikit-learn quand on charge le modèle : `ml/plots.py` (matplotlib) et `ml/benchmark.py` (psutil) ne sont **jamais** importés par l'API.

Artefact C1 mesuré en phase 4 : `model.joblib` = **144 494 octets**, `metadata.json` = **1 411 octets**.

## 3. Routes API ✅ (phase 5 ; aucune route existante n'a changé)

| Méthode | Route | Rôle | Codes |
|---|---|---|---|
| GET | `/health` | Liveness : le processus répond | 200 |
| GET | `/ready` | Readiness : modèle chargé et utilisable | 200 / 503 |
| POST | `/predict` | Prédiction | 200 / 422 / 500 |
| GET | `/model-card` | Métadonnées du modèle **réellement servi** | 200 / 503 |
| GET | `/metrics` | Métriques Prometheus (format texte) | 200 |
| GET | `/docs` | Swagger UI (`/openapi.json` = contrat complet, généré) | 200 |
| GET | `/model/input-schema` | Bornes, plages observées et valeurs de référence (formulaire du frontend) | 200 / 503 |
| GET | `/model/performance` | Évaluation de validation du modèle chargé (métriques, IC, courbes, calibration, comparaison) | 200 / 503 |
| GET | `/predictions` | Historique paginé et filtrable | 200 / 422 |
| GET | `/predictions/export` | Historique en CSV (mêmes filtres) | 200 / 422 |
| GET | `/predictions/stats` | Agrégats de l'historique pour le tableau de bord | 200 / 422 |
| GET | `/system/info` | État du service, du modèle, de la base et du runtime (sans secret ni chemin) | 200 |

Toutes les réponses portent l'en-tête `X-Request-ID` (repris de la requête s'il est valide, sinon généré), également présent dans les logs JSON.

## 4. Contrats JSON ✅ (finalisés en phase 5)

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
- Le frontend (livré en phase 7) lit ces bornes par `GET /model/input-schema`. **L'API reste la référence.**
- Les bornes rejettent les valeurs physiquement impossibles. Pour une valeur hors de la plage observée mais dans les bornes, la prédiction est une **extrapolation**. Le frontend peut l'afficher comme un avertissement (proposition à discuter).

### `POST /predict` — réponse 200

Réponse **réelle** observée le 2026-12-17 avec le modèle C1, pour la requête ci-dessus :

```json
{
  "id": 1,
  "created_at": "2026-12-17T14:39:52.914209Z",
  "prediction": 0,
  "label": "normal",
  "risk_score": 0.05446742374536859,
  "decision_threshold": 0.5,
  "calibrated": false,
  "model_version": "C1-b08daf0ec92d",
  "artifact_sha256": "b08daf0ec92d35c00bfd9e3062db4ab26f7527c4b268d9402d87375f823486f0",
  "out_of_range": [],
  "score_band": {"low": 0.0520, "high": 0.0574, "n": 150, "failures": 1, "observed_failure_rate": 0.0067},
  "stored": true
}
```

| Champ | Sens |
|---|---|
| `risk_score` | Score du modèle dans [0, 1]. **Ce n'est pas une probabilité calibrée** (`calibrated: false`) : C1 surestime le risque |
| `prediction`, `label` | `1` / `"failure_risk"` si `risk_score >= decision_threshold`, sinon `0` / `"normal"` |
| `score_band` | Sur le jeu de **validation**, machines dont le score tombait dans la même tranche, et combien ont réellement eu une panne. C'est le contexte honnête à afficher à la place d'une « probabilité » |
| `out_of_range` | Entrées valides mais **hors de la plage observée à l'entraînement** (extrapolation), avec la plage |
| `model_version` | Version du registre après promotion (phase 12). D'ici là, identifiant dérivé du contenu : `<config>-<12 premiers caractères du SHA-256 de l'artefact>` |
| `id`, `stored` | Identifiant dans l'historique ; `stored: false` et `id: null` si l'écriture a échoué |

### Réponse d'erreur (toutes les erreurs 4xx et 5xx)

```json
{
  "error": "validation_error",
  "message": "Invalid input. Fix the fields listed in 'details' and retry.",
  "details": [
    {"field": "product_type", "issue": "Input should be 'L', 'M' or 'H'", "received": "X"},
    {"field": "extra", "issue": "Extra inputs are not permitted", "received": 1}
  ],
  "request_id": "3c61a3c5ba904ffc9edb04d9afc066f8"
}
```

| `error` | Code HTTP | Quand |
|---|---|---|
| `validation_error` | 422 | Corps ou paramètres invalides (types, bornes, champ inconnu, JSON mal formé, `NaN`/`Infinity`, process < air) |
| `not_found` / `method_not_allowed` | 404 / 405 | Route ou méthode inconnue |
| `model_not_ready` | 503 | Bundle absent ou invalide (en-tête `Retry-After: 30`) |
| `internal_error` | 500 | Erreur inattendue : aucun détail interne n'est renvoyé, la trace est dans les logs avec le même `request_id` |

### `GET /model-card` — forme

Sections : `model_version`, `model_version_source` (`artifact_sha256` ou `registry`), `architecture`, `config`, `params`, `decision_threshold`, `score_is_calibrated`, `training` (dataset, lignes, SHA-256 des données, date, durée), `traceability` (SHA-256 de l'artefact, commit Git, `dvc_hash`, `mlflow_run_id`, SHA-256 du jeu de validation), `runtime`, `validation_metrics`, `promotion_policy`, `intended_use`, `out_of_scope`, `limitations`. Les champs pas encore produits (`dvc_hash`, `mlflow_run_id` avant les phases 10 et 11) valent `null`.

Garantie : `model_version` de `/model-card` est **toujours identique** à celle de `/predict` (test d'intégration), car les deux routes lisent le même bundle chargé en mémoire.

### Historique : paramètres de `/predictions` et `/predictions/export`

`limit` (1 à 200, défaut 50), `offset`, `label` (`normal` / `failure_risk`), `product_type`, `min_score`, `max_score` (0 à 1), `date_from`, `date_to` (ISO 8601, UTC si sans fuseau), `model_version`. Tri : du plus récent au plus ancien.


## 5. Sondes Kubernetes 🟡 (délais dérivés des mesures de phase 4 ; à confirmer dans le cluster)

Mesuré en local (Windows, processus neuf, médiane de 5) : démarrage jusqu'au « modèle prêt » en **1,6 à 2,2 s**, **3,3 s** au maximum. L'import des bibliothèques en représente presque tout ; `joblib.load` ne prend que **13 ms**. Une petite instance (vCPU partagé, disque EBS) peut être plusieurs fois plus lente. On prévoit donc une marge large, cohérente avec le budget `max_cold_start_seconds: 30` de la politique de promotion.

```yaml
startupProbe:                 # protects the slow first start, then hands over
  # /ready = 503 until a VERIFIED bundle is loaded (never because of the database)
  httpGet: { path: /ready, port: 8000 }
  periodSeconds: 2
  failureThreshold: 15        # up to 30 s to become ready
readinessProbe:
  httpGet: { path: /ready, port: 8000 }
  periodSeconds: 10
  failureThreshold: 3
livenessProbe:
  httpGet: { path: /health, port: 8000 }
  periodSeconds: 15
  failureThreshold: 3
  timeoutSeconds: 2           # a prediction takes 6-34 ms locally; /health does not predict
```

## 6. Ressources CPU / mémoire 🟡 (mesures locales réelles ; à vérifier dans le cluster)

### 6.0 Champion v3 (phase 14)

Le champion est passé de C1 (`max_depth` 5, 141 Kio) à **C2** (`max_depth` 8, **346,5 Kio**). Benchmark enregistré par le CT pour v3 : pic mémoire 170,6 Mio (v1 : 168,8), latence d'inférence p95 35,5 ms et démarrage à froid médian 5,6 s (v1 : 7,4 ms et 1,8 s), mais mesurés sur une machine chargée (6 serveurs locaux et un navigateur). Re-mesure dans les **mêmes** conditions, une ligne, 300 appels : v1 p95 33,8 ms, v3 p95 32,0 ms ([inference_latency_v1_v3.txt](evidence/phase14/inference_latency_v1_v3.txt)). Le changement de modèle ne modifie donc ni la mémoire ni la latence de façon notable ; les requests/limits du §6.2 restent valables, mais le `startupProbe` (§5) doit tolérer au moins 6 s de démarrage. **À vérifier dans le cluster.**

### 6.1 Mesures réelles (phase 4)

Source : `python -m ml.benchmark`, rapport `reports/benchmark/benchmark_local_windows.json` et 3 répétitions dans `reports/benchmark/runs/`.

**Machine** : Intel Core i7-12850HX (16 cœurs physiques, 24 logiques, CPU hybride P/E), 31,7 Gio de RAM, Windows 11, Python 3.12.10, sur secteur. D'autres applications tournaient (CPU système de 9 à 17 % au démarrage).

| Mesure | Valeur | Protocole |
|---|---|---|
| Entraînement C1 (4 900 lignes) | 0,23 s (médiane) ; 0,45 s lors d'une exécution lente | 1 échauffement + 5 répétitions |
| Démarrage à froid (imports + chargement) | 1,62 à 1,73 s (médiane), 3,3 s au maximum | 5 processus neufs par exécution |
| `joblib.load` seul | 12 à 13 ms | idem |
| Mémoire : interpréteur seul | 17 Mio | RSS d'un processus neuf |
| Mémoire : bibliothèques importées | 162 Mio | numpy + pandas + scikit-learn (+ scipy) |
| Mémoire : **modèle chargé, au repos** | **164 Mio** | le modèle lui-même ajoute environ 2 Mio |
| Mémoire : pic pendant le chargement | 165 Mio | `peak_wset` Windows |
| Mémoire : **pic pendant l'inférence** | **169 Mio** | après 200 prédictions unitaires + 1 lot de 1 500 lignes |
| Latence unitaire p50 / p95 / p99 | **6,1 / 7,2 / 7,9 ms** (4 exécutions stables : p95 de 7,1 à 7,3) | 100 appels d'échauffement + 5 × 400 appels ; dict → DataFrame d'une ligne → `predict_proba` |
| Latence au **pire** observé | p50 22,9 / p95 33,6 / p99 38,6 ms | 1re exécution, machine 3 à 4 fois plus lente (entraînement compris) ; cause non établie (cœurs E, gestion d'énergie ?) |
| Débit séquentiel (1 thread) | 157 à 164 prédictions/s (45/s au pire) | 1 / latence moyenne |
| Débit par lot | environ 150 000 lignes/s | `predict_proba` sur 1 500 lignes |
| CPU pendant les prédictions | **100 % d'un cœur** | temps CPU du processus / temps réel |

Décomposition d'un appel unitaire (≈ 15 ms au moment de la mesure) : RandomForest ≈ 55 %, `ColumnTransformer` ≈ 27 %, variables physiques ≈ 7 %, création du DataFrame < 1 %. Le coût est **fixe par appel** : un lot de 1 500 lignes coûte à peine plus qu'une seule ligne.

**Ces chiffres ne sont PAS des mesures Docker ou Kubernetes.** Ils ne comprennent ni HTTP, ni Uvicorn, ni FastAPI, ni la validation Pydantic, ni les limites cgroup. Ils mesurent le coût du modèle seul, sur un CPU de bureau rapide. Les mesures du conteneur et du pod (`docker stats`, `kubectl top pod`, latences `/metrics`) restent à faire en phase d'intégration, sur la vraie instance.

### 6.2 Pod FastAPI : requests et limits proposées

```yaml
resources:
  requests: { cpu: 250m,  memory: 256Mi }
  limits:   { cpu: 1000m, memory: 512Mi }
```

| Valeur | Justification |
|---|---|
| `memory request 256Mi` | 164 Mio mesurés au repos (modèle chargé), plus FastAPI, Uvicorn et Prometheus, **estimés** à +30 à 60 Mio (à mesurer en phase 5) : environ 200 à 230 Mio |
| `memory limit 512Mi` | Environ 2 fois le pic estimé. Marge pour un modèle plus gros (C2 a des arbres plus profonds) et pour les pics de requêtes. Le budget de la politique de promotion est de 300 Mio de pic mesuré |
| `cpu request 250m` | Charge de démonstration faible. Une prédiction occupe un cœur à 100 % pendant 6 à 34 ms |
| `cpu limit 1000m` | **Pas en dessous d'un cœur** : avec 250m, la limitation CFS étalerait une prédiction de 34 ms CPU sur plus de 100 ms de temps réel. Un worker Python n'utilise de toute façon qu'un seul cœur (GIL) |

### 6.3 Nombre de workers Uvicorn : **1 par pod**

- L'inférence est **liée au CPU et mono-thread** (100 % d'un cœur mesuré) : avec le GIL, un worker Python n'exploite qu'un seul cœur à la fois.
- Chaque worker supplémentaire **duplique** les 164 Mio (bibliothèques et modèle). Deux workers demanderaient environ 400 Mio par pod.
- Avec plusieurs workers, `prometheus_client` exige le mode multiprocess (`PROMETHEUS_MULTIPROC_DIR`), et les compteurs par processus deviennent plus délicats.
- Pour monter en charge, **augmenter les réplicas** du Deployment, avec un réplica par cœur disponible. Pour la démo, 1 réplica suffit ; 2 si la mémoire du nœud le permet (rolling update sans coupure).
- Le endpoint `/predict` sera une fonction **synchrone** (`def`, pas `async def`). FastAPI l'exécute alors dans son pool de threads, sans bloquer la boucle d'événements (phase 5).

### 6.4 Estimation prudente de toute la pile sur un seul nœud K3s (**non mesurée**)

| Composant | Mémoire (estimation) | CPU au repos | Remarque |
|---|---|---|---|
| Système (Ubuntu) + containerd | 300 à 500 Mio | faible | |
| K3s server (API server, scheduler, kine/SQLite, CoreDNS, Traefik, metrics-server) | 500 à 900 Mio | 0,1 à 0,3 vCPU | Le plan de contrôle consomme en continu |
| API FastAPI (1 à 2 réplicas) | 256 à 512 Mio (requests) | 0,25 à 0,5 | **mesuré localement** : 164 à 169 Mio par processus |
| Serveur MLflow 3.18 (+ SQLite sur PVC) | 300 à 600 Mio | faible | Ses workers gunicorn multiplient la mémoire |
| Prometheus (scrape 15 s, rétention courte) | 300 à 600 Mio | faible | Grandit avec la rétention et le nombre de séries |
| Grafana | 150 à 300 Mio | faible | |
| **Total** | **environ 1,8 à 3,4 Gio** | | **sans compter** les pics de déploiement (deux pods API pendant un rolling update) |

**Conclusions prudentes, à vérifier :**
- Une instance à **2 Gio** de RAM (classe t3.small) est **très probablement insuffisante** : le total estimé atteint ou dépasse 2 Gio avant même les pics.
- **4 Gio** (classe t3.medium) paraît le **minimum plausible**, avec peu de marge. **8 Gio** (classe t3.large) serait confortable.
- Ces chiffres sont des **ordres de grandeur, non mesurés**. Avant de choisir l'instance, il faut **déployer, puis mesurer** avec `kubectl top nodes`, `kubectl top pods -A` et `free -m`, au repos puis pendant un test de charge.
- L'entraînement du CT tourne sur le runner GitHub Actions, **pas** sur l'instance EC2 : il n'ajoute aucune charge au cluster.
- Les instances t3 fonctionnent avec des crédits CPU : un test de charge prolongé peut épuiser ces crédits et fausser les mesures.
- Disque : prévoir au moins 20 Gio (gp3). Il faut stocker les images (python 3.12 slim + scikit-learn, taille **à mesurer** au build) et les données de Prometheus.

## 7. Tests et couverture ✅ (backend en phase 5 ; frontend en phase 9)

```bash
python -m pip install -r requirements-dev.txt
python -m ruff check .
python -m ruff format --check .
python -m pytest --cov --cov-report=xml --cov-report=term
python scripts/check_env.py   # functional environment check
```

- `coverage.xml` est produit **à la racine** avec des chemins **relatifs** (`relative_files = true` dans `pyproject.toml`).
- Pour SonarQube Cloud : `sonar.python.coverage.reportPaths=coverage.xml`, `sonar.sources=app,ml,scripts`, `sonar.tests=tests`, `sonar.python.version=3.12`.
- Les tests d'intégration de l'API (`tests/integration/`) construisent eux-mêmes un **petit bundle réel** à partir de données synthétiques (entraînement, évaluation, packaging). Ils n'exigent **ni données, ni modèle, ni DVC, ni S3, ni MLflow**, ni base externe (SQLite en mémoire).
- Résultat local de la phase 5 : **274 tests réussis, couverture 96 %**.

**Frontend** (dossier `frontend/`, Node >= 22.22) :

```bash
npm ci
npm run lint && npm run format:check && npm run typecheck
npm run test:coverage   # Vitest + Testing Library + MSW (API simulée dans les tests uniquement) + axe-core
npm run build
```

- Rapport de couverture : `frontend/coverage/` (`lcov.info` pour SonarQube : `sonar.javascript.lcov.reportPaths=frontend/coverage/lcov.info`, `sonar.sources` + `frontend/src`, exclure `frontend/src/**/*.test.ts*` et `frontend/src/test/**`).
- Les tests frontend n'ont besoin **ni de l'API, ni du modèle, ni du réseau** (MSW intercepte `fetch`).
- Résultats détaillés et commandes : [TESTING.md](TESTING.md).

## 8. Besoins AWS S3 et IAM 🟡 (région **eu-west-3**)

| Ressource | Usage | Accès CT (Doua) | Accès CD (Imane) |
|---|---|---|---|
| Bucket `…-dvc` (ou préfixe `dvc/`) | Remote DVC (données) | Lecture + écriture | Aucun |
| Préfixe `mlflow-artifacts/` | Artefacts MLflow | Lecture + écriture | Lecture |
| Préfixe `releases/vN/` | Bundles des modèles **acceptés** | Écriture | **Lecture seule** |

- **Authentification CI : GitHub Actions OIDC** (`aws-actions/configure-aws-credentials`, `permissions: id-token: write`). Le trust est limité au dépôt et à la branche `main` (`token.actions.githubusercontent.com:sub = repo:AouannarDoua/MaintenanceOps:ref:refs/heads/main`). **Aucune clé d'accès** n'est stockée dans GitHub.
- Deux rôles à privilèges minimaux : `maintenanceops-ct` et `maintenanceops-cd`.
- Bucket : chiffrement SSE-S3, blocage de l'accès public, versioning activé (protection des releases).
- Volume des données **mesuré** en phase 2 : 1,10 Mo au total (1 096 378 octets : fichier brut de 0,52 Mo, quatre partitions, D1 et manifestes). Artefacts de modèle **mesurés** en phase 4 : 146 Ko par version (`model.joblib` + `metadata.json`). Total attendu : quelques dizaines de Mo.
- **DVC livré (phase 10)** : `dvc.yaml`, `dvc.lock`, pointeurs `.dvc` committés ; remote **local temporaire** (`var/dvc-remote`, configuré dans `.dvc/config.local`, non committé). Volume réel du remote : 7 objets, 392 Ko. Pour brancher S3 : `dvc remote add -d s3 s3://<bucket>/dvc` puis `dvc remote modify s3 region eu-west-3` (committé, sans secret) et `dvc push -r s3` ([DVC.md §4](DVC.md)).
- Dans un job CI : `pip install -r requirements-ml.txt`, credentials OIDC, puis `dvc pull` (ou `dvc pull data/train/train.csv.dvc data/splits/validation.csv.dvc data/splits/test.csv.dvc` pour ne récupérer que les entrées du pipeline) et `dvc repro`.
- Compte GitHub propriétaire (pour le trust OIDC) : `AouannarDoua`.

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

**Livré en phase 11 (local)** : `ml/tracking.py` et un serveur MLflow local (`sqlite:///var/mlflow/mlflow.db`, artefacts dans `var/mlflow/artifacts`, port 5000 ; commande dans [MLFLOW.md](MLFLOW.md)). Historique local : v1 (C1/D1, phase 11), v2 (C1/D2, scénario A), puis **v3 = `champion`** (C2/D2, artefact `4fcf2d3d…c499`, run `8ec6f3d671e349c2b462168283df7f02`, scénario B) ; détail dans [SCENARIOS.md](SCENARIOS.md). Pour passer au serveur partagé : définir `MLFLOW_TRACKING_URI` (et, si besoin, `MLFLOW_TRACKING_USERNAME` / `MLFLOW_TRACKING_PASSWORD`), puis **migrer l'historique local** (copie de `mlflow.db` et des artefacts, procédure vérifiée en §16.5) ou, à défaut, ré-enregistrer le champion par `python -m ml.ct run --force` (numérotation repartant à 1).

## 10. Contrat CT → CD ✅ côté CT (phase 12) ; CD à brancher par Imane

Détails, exemple réel et garanties : [CONTINUOUS_TRAINING.md §5](CONTINUOUS_TRAINING.md). Le contrat a été exercé de bout en bout en local en phase 14 (scénarios A et B : `release` → déploiement staging → smoke test 12/12 → `confirm`) ; les refus (A1, B1, D) n'ont produit ni version, ni bundle, ni déploiement.

**Bundle à déployer aujourd'hui (champion v3)** : `var/releases/v3/` sur la machine de Doua, ou téléchargé depuis MLflow (§16.4) ; **à copier une fois à la main sur S3** (§16.4), car aucun cycle CT ne le republiera ; `model_version=v3`, `artifact_sha256=4fcf2d3d935b6cacb519baae26747ad68cce8942eda8648245f699257e2ec499`, `mlflow_run_id=8ec6f3d671e349c2b462168283df7f02`.

- Workflow CT : [`.github/workflows/ct.yml`](../.github/workflows/ct.yml), désactivé tant que la variable de dépôt `CT_ENABLED` ≠ `true`. Variables à créer : `CT_ENABLED`, `AWS_REGION`, `AWS_CT_ROLE_ARN`, `MLFLOW_TRACKING_URI`, `RELEASES_S3_URI` ; secrets si auth MLflow : `MLFLOW_TRACKING_USERNAME`, `MLFLOW_TRACKING_PASSWORD`. L'action `aws-actions/configure-aws-credentials@v5` est à épingler sur un SHA.
- **Sorties du job `train-and-decide`** (= entrées du CD) : `status`, `model_version` (`vN`), `mlflow_run_id`, `bundle_s3_uri`, `bundle_manifest_sha256`, `artifact_sha256` ; `git_sha` = `github.sha`.
- **Le CD doit** : vérifier le manifeste et chaque SHA-256 ; vérifier `promotion_status=accepted` sur la version MLflow ; construire l'image `model-vN-<sha7>` avec ce bundle ; déployer ; lancer `python scripts/smoke_test.py --api-url <svc> --expect-model-version vN --expect-sha256 <artifact_sha256> --check-metrics` ; rollback si échec ; sinon transmettre le rapport JSON au job `promote-champion` (`python -m ml.ct confirm --version N --smoke-report smoke.json`).
- L'appel au CD (`uses: ./.github/workflows/cd.yml`) est en commentaire à la fin de `ct.yml` : un fichier `uses:` absent rendrait le workflow invalide. À décommenter quand le CD existe.
- `concurrency: production-deploy` partagé par tous les jobs de déploiement ; le CT est lui-même en file (`ct-main`, jamais annulé).
- Un commit qui ne touche que l'application (frontend, API) se déploie avec le bundle du **champion** actuel : `python -m ml.tracking fetch --alias champion --dst <dir>` (SHA-256 vérifié), **jamais** « latest ».
- Dans l'exemple en commentaire de `ct.yml`, l'entrée `bundle_sha256` du CD correspond à la sortie `bundle_manifest_sha256` du job `train-and-decide`.
- **CI à corriger avant les pull requests** (garde `data/`/`models/`, contrôles du frontend) : instructions complètes en §17.

## 11. Métriques Prometheus ✅ (complétées en phase 13)

Liste complète, requêtes PromQL des panneaux Grafana et règles d'alerte proposées : [MONITORING.md](MONITORING.md) et [monitoring/prometheus_rules.example.yml](monitoring/prometheus_rules.example.yml).

- Scrape : `GET /metrics` sur le port 8000 du pod (pas d'authentification sur cette route ; ne pas l'exposer par l'ingress public). **1 worker Uvicorn par pod** (pas de mode multiprocess).
- Nouveautés phase 13 : `prediction_failures_total{reason}`, `invalid_prediction_fields_total{field}`, `app_info{version,git_sha}` ; `model_info` porte aussi `mlflow_run_id` et `git_commit`. Les noms existants n'ont pas changé.
- Renseigner `APP_VERSION` et `APP_GIT_SHA` dans le Deployment pour `app_info`.
- À faire côté DevOps : `promtool check rules`, brancher les règles dans Prometheus, router les sévérités (`critical`, `warning`, `info`) dans Alertmanager, créer le tableau de bord Grafana.

## 12. Smoke tests ✅ (script livré en phase 9 ; intégration CD en attente)

`scripts/smoke_test.py` (bibliothèque standard Python uniquement : aucune dépendance à installer dans le job CD).

```bash
# À travers le frontend déployé (même chemin que le navigateur : /api/...)
python scripts/smoke_test.py --frontend-url https://<hôte> --expect-model-version <version> --expect-sha256 <sha256>
# Directement sur le service API (dans le cluster), avec /metrics
python scripts/smoke_test.py --api-url http://<service-api>:8000 --check-metrics --expect-sha256 <sha256>
```

| Vérification | Condition de succès |
|---|---|
| `GET /` et une route client (`/history`) | 200 `text/html` (fallback SPA) — seulement avec `--frontend-url` |
| `GET /health` | 200 `{"status":"ok"}` |
| `GET /ready` | 200 `ready` (attend jusqu'à `--ready-timeout`, défaut 60 s) |
| `GET /model-card` | même `model_version` que `/ready` ; `--expect-model-version` et `--expect-sha256` comparés |
| `GET /model/input-schema` | 200, 5 champs numériques |
| `POST /predict` invalide | 422, enveloppe `validation_error` avec `request_id` |
| `POST /predict` valide | 200, `0 ≤ risk_score ≤ 1`, `calibrated=false`, classe cohérente avec le seuil, version attendue |
| Historique | la prédiction est relue dans `GET /predictions` |
| `GET /predictions/export` | 200 `text/csv` |
| `GET /model/performance` | 200, `test_set_used=false` |
| `GET /metrics` (option `--check-metrics`) | `model_loaded 1.0` et `predictions_total` présents |

- Sortie : rapport JSON sur stdout ; **code 0** si tout passe, **1** sinon (à utiliser pour déclencher le rollback).
- La vérification de prédiction **écrit une ligne** dans l'historique ; `--skip-predict` l'évite.
- Testé : 5 tests d'intégration contre un vrai serveur uvicorn (`tests/integration/test_smoke_test.py`) et exécution réelle à travers le build de production (`vite preview` + proxy `/api`) : 13/13 vérifications réussies ([docs/evidence/phase9/smoke_test_frontend_proxy.json](evidence/phase9/smoke_test_frontend_proxy.json)).

## 13. Rollback ✅ côté MLflow (phase 12) ; exécution par le CD

En cas d'échec des smoke tests : `kubectl rollout undo` (Imane). L'alias `champion` **n'est pas modifié** (`ml.ct confirm` refuse un rapport en échec ou qui n'a pas vérifié la version et le SHA-256), donc le modèle stable précédent reste la référence pour les comparaisons et les reconstructions d'image. L'alias `candidate` reste sur la version refusée au déploiement, pour l'enquête ; le cycle suivant le remplace.

## 14. Traçabilité ✅

Une livraison relie : la version du modèle (`vN`), le commit Git (40 caractères), le run MLflow, le hash DVC des données, le tag et le **digest** de l'image Docker.

Le digest est enregistré comme tag de la version MLflow et comme annotation du Deployment K8s. Il ne figure pas dans `metadata.json`, car il n'est connu qu'après la construction de l'image.

**Historique réécrit le 2026-12-19** : les identifiants de commits ont changé sur toutes les branches. Un clone antérieur est à refaire (ne pas pousser depuis l'ancienne copie). Le `git_commit` de v1, v2 et v3 (bundle, MLflow, `/metrics`) reste l'ancien identifiant ; correspondance dans [COMMIT_MAP.md](COMMIT_MAP.md).

## 15. État final et intégrations en attente (DevOps)

Ma partie (application web, ML, MLOps) est terminée et vérifiée en local (phases 0 à 14). Tout ce qui suit dépend de l'infrastructure d'Imane et reste **en attente d'intégration DevOps** ; rien n'a été déployé dans le cloud.

| # | Élément | Ce qui est prêt (Doua) | À faire (Imane) | Réf. |
|---|---|---|---|---|
| 1 | CI | tests backend (ruff, pytest ≥ 90 %), frontend (lint, types, Vitest, build), smoke test | **corriger la garde `data/`/`models/` (bloquant)**, puis ajouter la tâche frontend ; les nouveaux tests backend sont pris par `pytest` sans action | §7, §17 |
| 2 | Image Docker | contenu requis (§2), `requirements.txt`, bundle vérifiable par SHA-256 | Dockerfile API + frontend, tag `model-v3-4fcf2d3`, digest enregistré | §2, §14 |
| 3 | DVC remote S3 | pipeline `dvc.yaml`, pointeurs et `dvc.lock` committés, remote local testé | bucket S3 eu-west-3, rôle IAM, `dvc remote add` dans le dépôt (sans secret), `dvc push` initial | §8, [DVC.md](DVC.md) |
| 4 | MLflow partagé | `ml/tracking.py`, registry, alias, CLI `fetch` | serveur MLflow (K3s), stockage des artefacts, `MLFLOW_TRACKING_URI` ; reprendre l'historique local v1-v3 (§16.5) | §9 |
| 5 | CT dans GitHub Actions | `ct.yml` (désactivé), `ml/ct.py`, politique v1 gelée | variables/secrets, OIDC AWS, `CT_ENABLED=true`, épingler les actions par SHA | §10, [CONTINUOUS_TRAINING.md](CONTINUOUS_TRAINING.md) |
| 6 | CD | contrat de sortie du CT, `ml.ct confirm`, smoke test avec version et SHA-256 | workflow `cd.yml`, déploiement K3s, rollback `kubectl rollout undo`, job `promote-champion` | §10, §12, §13 |
| 7 | Kubernetes | sondes (`/health`, `/ready`), ressources mesurées, 1 worker par pod, variables | manifests, Secrets, volume ou base pour l'historique (`DATABASE_URL`), ingress `/api` | §2, §5, §6 |
| 8 | Monitoring | `/metrics` complet, PromQL, 8 règles proposées, test de cohérence | Prometheus (scrape), `promtool check rules`, Alertmanager, tableau de bord Grafana | §11, [MONITORING.md](MONITORING.md) |
| 9 | E2E Playwright | sélecteurs accessibles, pages testées en unitaire (71 tests) | tests E2E sur l'environnement déployé | §7 |
| 10 | SonarQube Cloud | rapports `coverage.xml` (backend) et `lcov.info` (frontend) | projet SonarQube Cloud, quality gate | §7 |

Points d'attention : la base d'historique locale (`var/maintenanceops.db`) est un SQLite de démonstration (un pod, pas de partage) ; `feature/ml-training`, `feature/backend-api`, `feature/frontend` et `feature/mlops` sont publiées ; `scenario/d-rejected` reste locale chez Doua : c'est une preuve de refus, à ne **jamais** fusionner.

## 16. Récupérer le code, les données, le bundle v3 et l'historique MLflow

Aucune donnée, aucun modèle et aucune base ne sont dans Git. Voici comment obtenir chaque élément ; chaque procédure a été **exécutée et vérifiée le 2026-12-17** dans un clone propre ou sur une copie, sauf mention contraire.

### 16.1 Code

Branches empilées `feature/ml-training` → `feature/backend-api` → `feature/frontend` → `feature/mlops`, à fusionner dans `develop` par pull requests (ordre : §17.3). Dès maintenant, tout le code est sur `feature/mlops` : `git clone https://github.com/AouannarDoua/MaintenanceOps.git` puis `git switch feature/mlops` (`develop` ne contient encore que le squelette du projet). Après les fusions : `git switch develop`. La branche locale `scenario/d-rejected` (preuve du scénario D) n'est **pas** publiée.

### 16.2 Données (aujourd'hui, sans remote DVC)

Reconstruction déterministe à partir du fichier public UCI : procédure « From a fresh clone » du [README](../README.md). Vérification : les 5 fichiers reconstruits (4 splits + D2) ont exactement le md5 des pointeurs `.dvc` committés ; `dvc repro` redonne un `model.joblib` de SHA-256 `4fcf2d3d…2ec499` (= v3) et des métriques de validation identiques ; l'API démarrée sur ce bundle passe le smoke test 11/11. Seul `models/metadata.json` diffère (date et commit d'entraînement) : ne pas committer `dvc.lock` ni les `.dvc` modifiés (`git restore dvc.lock data`).

### 16.3 Données (cible : remote S3)

Quand le bucket et le rôle existent (§8) : `dvc remote add -d s3 s3://<bucket>/dvc` puis `dvc remote modify s3 region eu-west-3`, committés dans `.dvc/config` (aucun secret : identifiants via OIDC ou profil AWS). Doua pousse ensuite tout l'historique depuis sa machine, qui possède le cache de D1, D2 et des splits (~1,1 Mo) : `dvc push --all-commits`. Ensuite, n'importe quel clone fait `dvc pull`. *Non testé : il dépend du bucket.*

### 16.4 Bundle officiel v3 (à déployer)

| Élément | Valeur |
|---|---|
| Version | `v3` (registry `maintenanceops-failure-classifier`, alias `champion`) |
| Run MLflow | `8ec6f3d671e349c2b462168283df7f02` |
| `artifact_sha256` | `4fcf2d3d935b6cacb519baae26747ad68cce8942eda8648245f699257e2ec499` |
| SHA-256 de `manifest.json` | `51ce96aebce4f9ad3f8f986068fc7081224d805b481328b6960fe28e7258e670` |
| Contenu | 7 fichiers, 436 Kio : `model.joblib`, `metadata.json`, `evaluation.json`, `input_profile.json`, `promotion_policy.json`, `selection.json`, `manifest.json` |

Le bundle est stocké comme artefact `bundle/` du run v3 dans MLflow : `mlflow artifacts download -r 8ec6f3d671e349c2b462168283df7f02 -a bundle -d <dossier>` (avec `MLFLOW_TRACKING_URI`). Vérifié : 7/7 fichiers identiques à la release locale `var/releases/v3`. L'API recalcule les SHA-256 du manifeste au démarrage et refuse un bundle altéré. Smoke test après déploiement : `--expect-model-version v3 --expect-sha256 4fcf2d3d935b6cacb519baae26747ad68cce8942eda8648245f699257e2ec499`. Le bundle reconstruit en §16.2 porte le label `C2-4fcf2d3d935b` : même artefact, mais seul le bundle officiel porte `v3` et les identifiants du registry.

**Première publication sur S3 (manuelle)** : quand le bucket existe, `aws s3 cp --recursive <dossier du bundle v3> s3://<bucket>/releases/v3/`, avec un profil autorisé à écrire dans `releases/`. Le CT ne publie qu'un candidat accepté **et différent** du champion : une fois l'historique migré (§16.5), un réentraînement de la configuration actuelle redonne le même modèle et se termine au mieux par `unchanged`, sans publication. *Non testé : il dépend du bucket.*

### 16.5 Historique MLflow (7 runs, versions v1 à v3)

Les artefacts sont référencés en URI relatives (`mlflow-artifacts:/1/<run>/…`), donc l'historique local est **portable tel quel** : copier `var/mlflow/mlflow.db` (1,2 Mo) et `var/mlflow/artifacts/` (4 Mo), puis lancer `mlflow server --backend-store-uri sqlite:///<chemin>/mlflow.db --artifacts-destination <dossier ou s3://<bucket>/mlflow-artifacts>` (après `aws s3 sync` du dossier `artifacts/` vers ce préfixe S3). Vérifié sur une copie servie par un second serveur local : `champion = 3`, versions 1, 2 et 3, `python -m ml.tracking fetch --alias champion` renvoie l'artefact v3 avec SHA-256 vérifié. Variante avec PostgreSQL : nécessite une migration de base (non testée). Alternative sans migration : sur un serveur vide, `python -m ml.ct run --force` ré-enregistre le champion, mais la numérotation repart à 1 (la traçabilité reste assurée par le SHA-256 et le commit). La copie des fichiers est faite par Doua (transfert hors Git, vers le volume ou le bucket fourni par Imane).

## 17. Corriger le CI et fusionner les branches (à faire par Imane, en premier)

État au 2026-12-19 : aucune pull request n'est ouverte et `feature/ci` n'a pas été modifiée par Doua. La correction du CI est faite par Imane ; l'ouverture et la fusion des pull requests attendent l'accord de Doua.

### 17.1 Correction bloquante : la garde `data/` / `models/`

**Problème** : l'étape « Guard - no dataset, model or secret file in the checkout » de `.github/workflows/ci.yml` refuse tout fichier dans `data/` et `models/`, sauf `.gitkeep`. Depuis la phase 10, `feature/mlops` y versionne 8 fichiers légitimes (6 pointeurs `.dvc`, `manifest.json`, `split_manifest.json`), sans aucune ligne de données. La pull request de `feature/mlops` échouerait donc.

**Où** : branche `feature/ci`, fichier `.github/workflows/ci.yml`, ligne 58. Rien d'autre à changer dans cette étape.

```diff
-          found=$(find data models -type f ! -name .gitkeep 2>/dev/null || true)
+          found=$(find data models -type f ! -name .gitkeep ! -name '*.dvc' ! -name manifest.json ! -name split_manifest.json 2>/dev/null || true)
```

```bash
git fetch origin
git switch feature/ci
# modifier la ligne 58, puis :
git diff                      # une seule ligne changée
git add .github/workflows/ci.yml
git commit -m "ci: allow DVC pointers and data manifests in the data guard"
git push origin feature/ci    # push normal, jamais --force
```

**Vérifier la nouvelle ligne** (Git Bash ou Linux, dans un clone **neuf** sur `feature/mlops`, sans données reconstruites) :

```bash
git switch feature/mlops
find data models -type f ! -name .gitkeep | wc -l    # 8 : l'ancienne garde échoue
find data models -type f ! -name .gitkeep ! -name '*.dvc' ! -name manifest.json ! -name split_manifest.json    # aucune ligne : la garde corrigée passe
```

Ne pas supprimer la garde et ne pas exclure tout `data/` : elle doit continuer à refuser un vrai fichier CSV ou un modèle.

### 17.2 Ajouter les contrôles du frontend

Le CI ne vérifie que Python. À ajouter **après** la fusion de `feature/frontend` (étape 4 du §17.3) : avant, le dossier `frontend/` n'existe pas dans `develop` et la tâche échouerait. Créer une branche depuis `develop` (par exemple `feature/ci-frontend`) et ajouter cette tâche sous `jobs:` dans `ci.yml`, au même niveau que `lint-and-test` :

```yaml
  frontend:
    name: frontend
    runs-on: ubuntu-24.04
    timeout-minutes: 20
    defaults:
      run:
        working-directory: frontend
    steps:
      - name: Check out the repository
        uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          persist-credentials: false
      - name: Set up Node.js
        uses: actions/setup-node@8fccf151e3ba8038c300f83b40c8fd1e94f9c5ce # v7.2.0
        with:
          node-version: "24"
          cache: npm
          cache-dependency-path: frontend/package-lock.json
      - run: npm ci
      - run: npm run lint
      - run: npm run format:check
      - run: npm run typecheck
      - run: npm run test:coverage
      - run: npm run build
```

### 17.3 Ordre des pull requests

| Étape | Pull request | Base | Remarque |
|---|---|---|---|
| 1 | `feature/ci` | `develop` | avec la correction §17.1 ; à fusionner en premier pour que les suivantes soient vérifiées |
| 2 | `feature/ml-training` | `develop` | contient aussi `feature/data-preparation`, qui n'a pas besoin de sa propre PR |
| 3 | `feature/backend-api` | `develop` | API FastAPI |
| 4 | `feature/frontend` | `develop` | application web et smoke test |
| 5 | `feature/ci-frontend` (à créer) | `develop` | tâche frontend §17.2 |
| 6 | `feature/mlops` | `develop` | DVC, MLflow, CT, monitoring, documentation |
| 7 | `develop` | `main` | après un CI vert sur `develop` |

- **Une PR à la fois, toujours vers `develop`** : ouvrir la suivante seulement après la fusion de la précédente. Les branches étant empilées, chaque PR ne montre alors que sa propre partie. `ci.yml` ne se déclenche que pour les PR vers `develop` ou `main` : une PR ouverte vers une autre branche `feature/…` ne serait **pas vérifiée**, et changer sa base ensuite ne relance pas le CI.
- **« Create a merge commit » pour toutes les PR**, ni squash ni rebase : ces deux méthodes créent de nouveaux identifiants de commits et casseraient la traçabilité ([COMMIT_MAP.md](COMMIT_MAP.md)). On peut désactiver les deux autres méthodes dans *Settings → General → Pull Requests*, et ne pas activer « Require linear history ».
- **Protection de `develop` et `main`** : rendre obligatoire le contrôle `lint-and-test` (GitHub ne le propose qu'après une première exécution), puis `frontend` après l'étape 5 ; interdire le force push.
- Ne pas supprimer une branche `feature/…` avant la fin de l'étape 7.
- À l'étape 7, `ct.yml` se déclenche sur `main`, mais sa tâche est ignorée tant que `CT_ENABLED` ne vaut pas `true`.

### 17.4 Ce qui a été vérifié

Simulation du 2026-12-19 dans un clone jetable : fusions successives dans `develop`, dans l'ordre du §17.3, sans aucun conflit. Commandes du CI rejouées après chaque fusion :

| Après la fusion de | Fichiers bloqués par la garde actuelle | Par la garde corrigée | ruff | pytest | Couverture (seuil 90 %) |
|---|---|---|---|---|---|
| `feature/ci` | 0 | 0 | OK | 26 réussis | 100 % (pas encore de code mesuré) |
| `feature/ml-training` | 0 | 0 | OK | 187 réussis, 6 ignorés | 95,72 % |
| `feature/backend-api` | 0 | 0 | OK | 268 réussis, 6 ignorés | 96,13 % |
| `feature/frontend` | 0 | 0 | OK | 273 réussis, 6 ignorés | 96,13 % |
| `feature/mlops` | **8** | 0 | OK | 321 réussis, 6 ignorés | 92,87 % |

- Les 6 tests ignorés demandent les données réelles, absentes du CI : c'est normal.
- La garde corrigée refuse toujours un `.csv` ajouté dans `data/` et un `.joblib` ajouté dans `models/`.
- Frontend, sur l'état final : les six commandes du §17.2 réussissent (71 tests, couverture 95,76 % des instructions).
- **Limite** : simulation sous Windows (Python 3.12, Node 24), pas sur le runner Ubuntu. Le YAML du §17.2 est valide une fois inséré dans `ci.yml`, mais la tâche n'a **pas encore été exécutée sur GitHub Actions**.

## 18. Journal des changements

| Date | Version | Changement |
|---|---|---|
| 2026-12-16 | 0.1 | Création : contrats d'API, exécution, variables, S3/IAM, MLflow, CT→CD, métriques (provisoires) |
| 2026-12-19 | 0.17 | §17 : correction de la garde du CI (par Imane), tâche frontend, ordre et méthode de fusion des pull requests. **Corrections** : v3 est à copier à la main sur S3, le CT ne le republiera pas (§10, §16.4) ; noms du remote DVC (`s3`) et du préfixe MLflow harmonisés (§16) ; état des branches (§15, §16.1) |
| 2026-12-19 | 0.16 | Historique Git réécrit (fichiers identiques) : nouveaux identifiants de commits, table [COMMIT_MAP.md](COMMIT_MAP.md), clone à refaire (§14) |
| 2026-12-17 | 0.15 | Préparation de la publication : récupération du code, des données, du bundle v3 et de MLflow (§16, procédures vérifiées) ; correctif de la garde CI testé et vérification du frontend à ajouter au CI (§10) |
| 2026-12-17 | 0.14 | Phase 14 : scénarios A-D exécutés ; **champion v3** (C2/D2) ; mesures v3 (§6.0) ; bundle à déployer (§10) ; état final et liste des intégrations en attente (§15) |
| 2026-12-17 | 0.13 | Phase 13 : métriques complétées (§11), règles d'alerte et PromQL proposées, Model Card avec identifiants du registry |
| 2026-12-17 | 0.12 | Phase 12 : `ct.yml` (désactivé jusqu'à `CT_ENABLED`), contrat CT → CD réel (§10), rollback (§13), garde CI à adapter pour les pointeurs DVC |
| 2026-12-17 | 0.11 | Phase 11 : MLflow local, Model Registry, alias `candidate` / `champion` ; v1 = champion (§9) ; le bundle servi porte `model_version=v1`, `mlflow_run_id` et `registry` |
| 2026-12-17 | 0.10 | Phase 10 : DVC en place (§8) ; `metadata.json` porte `dvc_hash` (md5 DVC des données d'entraînement) ; le remote S3 reste à brancher par Imane |
| 2026-12-17 | 0.9 | Phase 9 : `scripts/smoke_test.py` livré (§12, options réelles `--frontend-url`, `--api-url`, `--expect-model-version`, `--expect-sha256`, `--check-metrics`) ; tests frontend et couverture lcov (§7). Le frontend traite un 502/503/504 **sans enveloppe JSON** comme « API injoignable » : le proxy ne doit pas réécrire les 503 de l'API (qui portent l'enveloppe `model_not_ready`) |
| 2026-12-17 | 0.8 | Phase 8 : pages Model Performance et Model Information. **Aucun changement de contrat d’API** (lecture de `GET /model/performance` et `GET /model-card`) |
| 2026-12-17 | 0.7 | Phase 7 : pages Prediction et History. **Aucun changement de contrat d’API.** Le frontend appelle `GET /model/input-schema`, `POST /predict`, `GET /predictions` et `GET /predictions/export` (lien de téléchargement même origine : le proxy doit transmettre `Content-Disposition`) |
| 2026-12-17 | 0.6 | Phase 6 : build du frontend (§1) : dossier, Node, `npm ci`, sortie statique `dist/`, `VITE_API_BASE_PATH` au build, fallback SPA, proxy `/api` |
| 2026-12-17 | 0.5 | Phase 5 (backend) et **nouvelle répartition** (le frontend passe à Doua). **Changements du contrat** : `failure_probability` renommé `risk_score` (+ `decision_threshold`, `calibrated`, `score_band`, `out_of_range`, `id`, `stored`) ; enveloppe d'erreur finale avec `request_id` ; 7 nouvelles routes (§3) ; `MODEL_DIR` pointe vers le **bundle** (défaut `bundle`) ; `CORS_ALLOWED_ORIGINS` vide par défaut (même origine via `/api`) ; nouvelles variables `DATABASE_URL`, `APP_ROOT_PATH`, `APP_GIT_SHA` ; **API avec état** (historique, §2) ; noms réels des métriques (§11, label `status` au lieu de `status_code`) ; dépendance `sqlalchemy` |
| 2026-12-17 | 0.4 | Phase 4 : ressources mesurées (§6.1), requests/limits proposées (§6.2), 1 worker Uvicorn par pod (§6.3), estimation de la pile complète (§6.4), sondes dérivées du démarrage mesuré (§5), dépendances d'inférence (§2), variables `*_NUM_THREADS` |
| 2026-12-17 | 0.3 | Phase 3 : contenu obligatoire de l'image Docker (§2, `ml/` requis pour charger le modèle), taille de l'artefact C1 |
| 2026-12-17 | 0.2 | Phase 2 : bornes d'entrée de `/predict` fixées (§4) ; données décrites dans [DATA_CARD.md](DATA_CARD.md) ; volume DVC/S3 mesuré (§8) |
