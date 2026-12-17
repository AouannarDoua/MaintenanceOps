# Phase 0 — Analyse du cahier des charges et architecture

> **MaintenanceOps — Intelligent Predictive Maintenance Platform with Automated DevOps & MLOps Pipeline**
> Partie ML & MLOps — Doua Aouannar · Partie DevOps & Cloud — Imane
> Document rédigé le 2026-12-16. Statut : **validé le 2026-12-16** (décisions au §15, planning révisé au §12).

**Avertissement.** MaintenanceOps est un prototype académique entraîné sur un dataset **synthétique** (AI4I 2020). Ce n'est pas un système industriel validé : ses prédictions ne doivent pas servir à des décisions réelles de maintenance.

---

## 1. Constat sur l'environnement local (mesuré le 2026-12-16)

| Élément | Constat | Conséquence |
|---|---|---|
| Dossier `MaintenanceOps/` | Vide, pas encore de dépôt Git | Phase 1 part de zéro, rien à supprimer |
| Python par défaut | 3.14.5 (`C:\Python314`) | Trop récent : certaines dépendances (MLflow, DVC et leurs sous-dépendances) risquent de ne pas avoir de wheels |
| Python 3.12 | 3.12.10 disponible via `py -3.12` | **Choix retenu : Python 3.12** (3.11 n'est pas installé ; 3.12 est supporté par toutes les bibliothèques du projet et existe en image `python:3.12-slim`) |
| Python 3.13 | Disponible | Non retenu : support plus récent, moins éprouvé pour la pile MLOps |
| Git | 2.54, `user.name` et `user.email` configurés, branche par défaut non définie | Utiliser `git init -b main` |
| Docker Desktop | 29.5.2 installé, **moteur arrêté** | À démarrer avant les tests Docker (phases 4 et 12) |
| AWS CLI | 2.43.7, fichier `config` présent, pas de fichier `credentials` | Identifiants à configurer plus tard (profil SSO ou clé temporaire), jamais dans le dépôt |
| Terraform / kubectl | 1.17.3 / présent | Utiles pour Imane, pas pour ma partie |
| DVC, MLflow | Non installés globalement | Installés dans le venv en phase 1 |
| GitHub CLI (`gh`) | Non installé | Optionnel (créer les PR en ligne de commande) |
| Machine | i7-12850HX, 16 cœurs / 24 threads, 31,7 Go RAM, 399 Go libres | Largement suffisant ; attention : les benchmarks locaux ne représentent pas un EC2 (voir §9) |

## 2. Dataset — vérification de la source officielle

Page UCI consultée le 2026-12-16 :

- Téléchargement : `https://archive.ics.uci.edu/static/public/601/ai4i+2020+predictive+maintenance+dataset.zip` (≈ 510 Ko, contient `ai4i2020.csv`).
- Licence **CC BY 4.0** : réutilisation autorisée avec citation.
- 10 000 instances, pas de valeurs manquantes déclarées.
- DOI : `10.24432/C5HS5C`. Article associé : S. Matzka (2020), *Explainable Artificial Intelligence for Predictive Maintenance Applications*.
- La page nomme l'identifiant `UID` alors que le CSV utilise historiquement `UDI`. **Le nom réel sera vérifié en phase 2** et le schéma de validation sera écrit à partir du fichier téléchargé.

**Points à vérifier en phase 2 (non encore mesurés) :**
- Le taux de pannes, qu'on attend autour de 3 à 4 %.
- La cohérence entre `Machine failure` et les indicateurs `TWF/HDF/PWF/OSF/RNF` : on s'attend à des lignes où la panne n'a aucun type associé, et à des lignes `RNF=1` sans panne.

**Conséquence de la taille.** Avec 15 % de validation, soit 1 500 lignes, et environ 3,4 % de pannes, le jeu de validation contiendra **environ 50 pannes**. Un seul faux négatif fait varier le recall d'environ 2 points. Cette contrainte influence directement la règle de promotion (§8).

## 3. Analyse des exigences

### 3.1 Exigences du professeur, projet complet

| # | Exigence | Responsable | Phase (Doua) |
|---|---|---|---|
| E1 | Vraie application web ML déployée sur le cloud | Doua (API) + Imane (front, cloud) | 5, 12 |
| E2 | Git + stratégie de branches + PR | Les deux | 1 → 13 |
| E3 | Tests automatisés | Doua (unit/intégration) + Imane (E2E) | 6 |
| E4 | SonarQube Cloud + Quality Gate | Imane (config), Doua (`coverage.xml`, qualité du code) | 6, 12 |
| E5 | Docker | Imane (Dockerfile, Hub), Doua (contrat d'exécution) | 12 |
| E6 | CI/CD | Imane (CI/CD), Doua (CT et contrat CT→CD) | 9, 12 |
| E7 | Terraform + Kubernetes | Imane, Doua fournit requests et limits | 4, 12 |
| B1 | **Bonus** Continuous Training avec DVC et MLflow | Doua | 7 → 10 |
| B2 | **Bonus** Monitoring Prometheus, Grafana et alertes | Doua (instrumentation) + Imane (stack) | 11 |

### 3.2 Exigences non négociables (garde-fous)

1. **Aucune fuite de la cible.** `TWF, HDF, PWF, OSF, RNF` sont exclues des features, ainsi que `UDI` et `Product ID`. Cette règle est vérifiée par un test automatique.
2. **Le jeu de test n'intervient jamais** dans l'entraînement, la sélection ou la promotion. Il sert uniquement au rapport final.
3. **Validation et test sont figés** et identiques pour D1 et D2. Ils sont versionnés par DVC et leur hash est vérifié.
4. **Aucun résultat inventé** : métriques, benchmarks, captures et liens viennent d'exécutions réelles.
5. **Aucun secret dans Git** : OIDC AWS, secrets GitHub, `.env` ignoré par Git.
6. Le **champion** n'est mis à jour **qu'après** un déploiement réussi et des smoke tests validés.
7. Model Card et `/predict` lisent **le même objet chargé en mémoire**. On n'interroge jamais « la dernière version MLflow ».

### 3.3 Faisabilité

**Le projet est faisable** avec des ressources modestes : un modèle tabulaire de petite taille (quelques Mo au plus), un entraînement de quelques secondes sur CPU, aucun GPU, et une API qui tient dans un petit pod. Les points délicats ne sont pas algorithmiques. Ils concernent l'**orchestration** (CT→CD, champion, rollback) et l'**infrastructure MLflow** (serveur persistant joignable par GitHub Actions). Ces points sont traités aux §7 et §10.

## 4. Décisions d'architecture (adaptations de la structure proposée)

| Décision | Justification |
|---|---|
| **Python 3.12** | 3.11 absent, 3.14 trop récent pour la pile MLOps, 3.12 stable et disponible en Docker slim |
| `ml/` et `app/` sont des **packages** (`__init__.py`) lancés avec `python -m ml.train` | Imports identiques sous Windows et Linux, pas de manipulation de `sys.path` |
| **`ml/features.py`** est la source unique de vérité : features, renommage et colonnes interdites | Partagé par l'entraînement, la validation, l'API et les tests. Évite qu'API et modèle divergent |
| Colonnes **renommées en snake_case** dès la préparation (`Air temperature [K]` → `air_temperature`) | **XGBoost refuse les noms de features contenant `[`, `]` ou `<`**. Les noms concordent aussi avec le JSON de l'API |
| **`ml/split_data.py`** est exécuté une seule fois pour figer `validation`, `test`, `pool_d1` et `pool_reserve` | Les splits ne sont jamais régénérés par le pipeline, ce qui garantit des jeux identiques entre versions |
| **`data/train/train.csv` est suivi par DVC** et contient D1, puis D2 | Le scénario A est un **vrai changement de données** : le hash `.dvc` change, ce qui déclenche le CT |
| `ml/promote.py`, `ml/package.py` et `ml/metadata.py` séparés | La promotion dépend de MLflow et du champion, donc elle n'est pas déterministe et reste **hors DVC**. Le pipeline DVC reste reproductible |
| **`promotion_policy.yaml`** à la racine, versionné | Exigence : règle enregistrée dans un fichier versionné, figée avant les scénarios A et B |
| **Trois fichiers de dépendances** : `requirements.txt` (service), `requirements-ml.txt` (entraînement), `requirements-dev.txt` (tests) | L'image Docker n'embarque pas DVC, MLflow, Matplotlib ni Jupyter : image plus légère et surface d'attaque réduite |
| `scripts/smoke_test.py` écrit par Doua, exécuté par le CD d'Imane | Le smoke test vérifie le **contrat ML** (version servie = version attendue) |
| `examples/` contient des requêtes valides et invalides (`.http` + JSON) | Exigence §10 ; ces fichiers servent aussi au frontend et aux démonstrations |
| Évaluation sur le **test** dans un script séparé (`ml/final_report.py`), lancé en phase 13 | Le test ne peut pas influencer la promotion, même par accident |
| **1 worker Uvicorn par pod**, mise à l'échelle par réplicas | `prometheus_client` en multi-worker exige le mode multiprocess, source fréquente de métriques fausses |

### 4.1 Arborescence cible

```text
MaintenanceOps/
├── app/                         # FastAPI serving (Doua)
│   ├── __init__.py
│   ├── main.py                  # app factory, lifespan, routes
│   ├── schemas.py               # Pydantic request/response contracts
│   ├── predictor.py             # loads bundle (model.joblib + metadata.json) once
│   ├── config.py                # env-based settings (MODEL_DIR, LOG_LEVEL...)
│   ├── monitoring.py            # Prometheus metrics + middleware
│   └── logging_config.py        # structured JSON logging
├── ml/                          # training pipeline (Doua)
│   ├── __init__.py
│   ├── features.py              # single source of truth: features, renames, leakage cols
│   ├── config.py                # params.yaml loading + validation
│   ├── download_data.py         # fetch from UCI + checksum
│   ├── validate_data.py         # schema/type/range/category checks -> report
│   ├── split_data.py            # ONE-TIME frozen stratified split
│   ├── build_training_set.py    # build D1 or D2 into data/train/train.csv
│   ├── prepare_data.py          # DVC stage: clean/rename -> data/processed
│   ├── preprocess.py            # ColumnTransformer + Pipeline factory
│   ├── train.py                 # DVC stage: fit pipeline, save joblib + metadata
│   ├── evaluate.py              # DVC stage: validation metrics + plots
│   ├── compare_models.py        # LR vs RF vs XGBoost study (phase 3-4)
│   ├── benchmark.py             # latency / memory / size / CPU measurements
│   ├── metadata.py              # metadata.json builder
│   ├── tracking.py              # MLflow logging helpers
│   ├── promote.py               # promotion rule, registry, champion alias
│   ├── package.py               # release bundle + sha256 manifest
│   └── final_report.py          # test-set evaluation, final report only
├── scripts/
│   └── smoke_test.py            # post-deploy contract check (run by CD)
├── notebooks/01_eda.ipynb
├── data/                        # contents tracked by DVC, never by Git
│   ├── raw/                     # ai4i2020.csv            (dvc add)
│   ├── splits/                  # validation/test/pool_d1/pool_reserve (dvc add, frozen)
│   ├── train/                   # train.csv = D1 then D2  (dvc add)
│   └── processed/               # DVC pipeline outputs
├── models/                      # model.joblib + metadata.json (DVC outs)
├── reports/{figures,metrics,validation,benchmark}/
├── examples/                    # api_requests.http, valid/invalid JSON payloads
├── tests/{unit,integration}/ + conftest.py
├── docs/                        # PHASE_0, DEVOPS_HANDOFF.md, MODEL_PROMOTION.md, EVIDENCE.md...
├── .github/workflows/ct.yml     # Continuous Training (Doua)
├── dvc.yaml · dvc.lock · params.yaml · promotion_policy.yaml
├── requirements.txt · requirements-ml.txt · requirements-dev.txt
├── pyproject.toml               # pytest, coverage, ruff configuration
├── .env.example · .gitignore · .gitattributes · .dvcignore
└── README.md
```

## 5. Architecture globale

```mermaid
flowchart LR
    subgraph Users["Utilisateurs"]
        U["Technicien / Ingénieur"]
    end
    subgraph GH["GitHub (repo public MaintenanceOps)"]
        CODE["Code + params.yaml + .dvc refs"]
        CI["CI/CD (Imane): tests, Sonar, Docker, deploy"]
        CT["ct.yml (Doua): Continuous Training"]
    end
    subgraph AWS["AWS"]
        S3D[("S3: DVC remote")]
        S3M[("S3: MLflow artifacts + releases")]
        subgraph EC2["EC2 + K3s (Imane)"]
            FE["Frontend (Imane)"]
            API["FastAPI + model (Doua)"]
            MLF["MLflow server + registry"]
            PROM["Prometheus / Grafana / Alertmanager (Imane)"]
        end
    end
    DH[("Docker Hub")]
    SQ["SonarQube Cloud"]

    U --> FE --> API
    CODE --> CI & CT
    CT -- "dvc pull" --> S3D
    CT -- "runs, registry" --> MLF
    MLF --> S3M
    CT -- "workflow_call (accepted only)" --> CI
    CI --> SQ
    CI -- "push image (model baked in)" --> DH
    DH --> API
    PROM -- "scrape /metrics" --> API
```

## 6. Architecture de ma partie ML & MLOps

### 6.1 Pipeline de données et d'entraînement

```mermaid
flowchart TD
    UCI["UCI zip (CC BY 4.0)"] --> DL["download_data.py<br/>+ sha256"]
    DL --> RAW[("data/raw/ai4i2020.csv<br/>DVC")]
    RAW --> SPLIT["split_data.py — ONE TIME<br/>stratified, seed=42"]
    SPLIT --> VAL[("validation 15%<br/>frozen")]
    SPLIT --> TEST[("test 15%<br/>frozen — final report only")]
    SPLIT --> P1[("pool_d1 = 70% of pool")]
    SPLIT --> PR[("pool_reserve = 30% of pool")]
    P1 --> BTS["build_training_set.py --version D1|D2"]
    PR -. "scenario A only" .-> BTS
    BTS --> TRAIN[("data/train/train.csv<br/>DVC")]

    subgraph DVC["dvc.yaml (dvc repro)"]
        V["validate"] --> PREP["prepare"] --> TR["train"] --> EV["evaluate"]
    end
    TRAIN --> V
    VAL --> V
    EV --> MET[("reports/metrics/validation.json<br/>plots")]
    TR --> ART[("models/model.joblib<br/>models/metadata.json")]
```

Tailles attendues (calculées, pas encore mesurées) : pool 7 000, **D1 = 4 900**, réserve = 2 100, **D2 = 7 000**, validation 1 500, test 1 500. Chaque découpage est stratifié sur `machine_failure`.

### 6.2 Artefact du modèle

Le fichier `model.joblib` contient **un seul objet** `sklearn.Pipeline` :

```mermaid
flowchart LR
    IN["DataFrame<br/>6 raw features"] --> CT["ColumnTransformer"]
    CT --> NUM["numeric: 5 cols<br/>StandardScaler"]
    CT --> CAT["product_type<br/>OneHotEncoder(categories=[L,M,H],<br/>handle_unknown='error')"]
    NUM & CAT --> CLF["Classifier<br/>RandomForest (C1/C2) | LR | XGB"]
    CLF --> OUT["predict_proba -> failure_probability"]
```

Le fichier `metadata.json` l'accompagne. Il contient la version, l'architecture, les paramètres, la configuration C1 ou C2, le dataset D1 ou D2, le hash DVC complet, le commit Git complet, le run MLflow, les métriques de validation, la durée d'entraînement, la date au format ISO 8601, les versions de `sklearn`, `numpy` et `python`, le sha256 du joblib et la liste des features.

**Probabilités.** Une RandomForest entraînée avec `class_weight="balanced"` produit des scores **non calibrés** : ils sont surestimés pour la classe minoritaire. L'API retourne donc `failure_probability` documentée comme un **score de risque estimé**. La calibration sera mesurée en phase 4 (Brier score et courbe de fiabilité).

### 6.3 Architecture API

```mermaid
flowchart LR
    C["Client / Frontend"] --> MW["Middleware Prometheus<br/>http_requests_total, duration"]
    MW --> R{"Route"}
    R --> H["/health -> liveness"]
    R --> RD["/ready -> model loaded?"]
    R --> P["/predict"]
    R --> MC["/model-card"]
    R --> M["/metrics"]
    P --> PV["Pydantic validation"]
    PV -- "422 + invalid_predictions_total" --> EH["RequestValidationError handler"]
    PV --> PRED["Predictor (singleton)<br/>loaded once in lifespan"]
    MC --> PRED
    PRED --> B[("model.joblib + metadata.json<br/>baked in image")]
```

`/predict` et `/model-card` lisent le **même objet** `Predictor`. Leur `model_version` est donc cohérente par construction, et un test d'intégration le vérifie.

## 7. Architecture du Continuous Training

### 7.1 Déclenchement (`ct.yml`)

- `on: push` sur `main`, avec `paths:` limités à `data/**/*.dvc`, `dvc.yaml`, `dvc.lock`, `params.yaml`, `ml/**`, `requirements-ml.txt` et `.github/workflows/ct.yml`. Une modification de `README.md` ne déclenche donc **aucun** réentraînement (scénario C).
- `concurrency: { group: ct-main, cancel-in-progress: false }` : les exécutions sont **mises en file**, jamais exécutées en parallèle, et aucune n'est annulée en cours d'entraînement.
- Les jobs de déploiement, ceux du CT comme ceux du CI/CD d'Imane, partagent un second groupe `production-deploy` : un seul déploiement peut avoir lieu à la fois.
- `permissions: id-token: write` pour l'**OIDC AWS** : aucune clé AWS stockée dans GitHub.

### 7.2 Séquence CT → CD

```mermaid
sequenceDiagram
    autonumber
    participant Dev as Doua (PR merged to main)
    participant CT as ct.yml (Doua)
    participant S3 as S3 (DVC remote)
    participant MLF as MLflow + Registry
    participant CD as cd.yml reusable (Imane)
    participant K8s as K3s (prod)

    Dev->>CT: push on main (paths filter)
    CT->>CT: checkout, setup Python 3.12, pip install, OIDC role
    CT->>S3: dvc pull
    CT->>CT: dvc repro (validate, prepare, train, evaluate)
    CT->>MLF: log run (params, metrics, plots, dvc hash, git sha, model)
    CT->>MLF: fetch champion metrics (alias "champion")
    CT->>CT: promote.py decide (promotion_policy.yaml)
    alt rejected
        CT->>MLF: tag run promotion_status=rejected
        CT-->>Dev: job summary, champion unchanged, no CD call
    else accepted
        CT->>MLF: register version N, alias "candidate", tag accepted
        CT->>CT: package.py: final metadata.json (model_version=vN) + sha256
        CT->>S3: upload releases/vN/ bundle
        CT->>CD: workflow_call(model_version, run_id, bundle_uri, sha256, git_sha)
        CD->>CD: verify sha256 + MLflow tag accepted
        CD->>K8s: build image with bundle, push, rollout
        CD->>K8s: smoke_test.py --expected-version vN
        alt smoke OK
            CD-->>CT: success
            CT->>MLF: alias "champion" -> vN, tag image digest
        else smoke KO
            CD->>K8s: rollback (kubectl rollout undo)
            CD-->>CT: failure, champion unchanged
        end
    end
```

### 7.3 Contrat CT → CD (résumé ; la version complète ira dans `docs/DEVOPS_HANDOFF.md`)

| Élément | Valeur |
|---|---|
| Mécanisme | `cd.yml` d'Imane exposé en **reusable workflow** (`on: workflow_call`), appelé par un job de `ct.yml` avec `needs: promote` et `if: needs.promote.outputs.accepted == 'true'` |
| Entrées | `model_version` (`v3`), `mlflow_run_id` (complet), `bundle_s3_uri` (`s3://<bucket>/releases/v3/`), `bundle_sha256`, `git_sha` (40 caractères) |
| Sortie attendue | `image_digest` (`sha256:...`), `deploy_status` |
| Garanties anti-déploiement d'un modèle refusé | (1) Le CD n'est appelé qu'après une décision `accepted`. (2) Le CD revérifie le tag MLflow `promotion_status=accepted` **et** le sha256 du bundle. (3) Les releases S3 ne sont écrites que pour les candidats acceptés. (4) Le rôle IAM du CD n'a qu'un accès en **lecture** sur `releases/`. |
| Déploiement pour un changement de code applicatif seul | Le CI/CD d'Imane construit l'image avec le bundle du **champion** actuel (alias MLflow → `releases/vN/`), **jamais** « latest » |
| Traçabilité | Tag d'image `model-vN-<git_sha7>`, digest enregistré comme tag MLflow de la version et comme annotation du Deployment K8s |

Le `metadata.json` embarqué dans l'image **ne peut pas contenir le digest de cette même image** : le digest n'est connu qu'après la construction. Le digest est donc tracé dans MLflow et dans Kubernetes, et la Model Card expose `model_version`, `git_commit` et `mlflow_run_id`, ce qui permet de retrouver l'image.

## 8. Règle de promotion (proposition, seuils figés après les premières expériences)

Fichier `promotion_policy.yaml`, versionné. **Tous les candidats sont comparés sur le même jeu de validation figé.**

1. **Pré-requis bloquants** : validation des données OK, `dvc repro` OK, tests du pipeline OK.
2. **Seuils absolus**, valeurs à fixer après les expériences de la phase 4 : `f1_macro ≥ A`, `recall_failure ≥ B`, `average_precision ≥ C`.
3. **Ressources** : taille de l'artefact ≤ S Mo, latence p95 d'inférence ≤ L ms, mémoire au pic ≤ M Mo, mesurées dans le CT.
4. **Comparaison au champion** (non-infériorité avec tolérance) : `f1_macro ≥ champion − 0,01`, `recall_failure ≥ champion − 0,02` (environ un faux négatif sur ~50 pannes) et `average_precision ≥ champion − 0,01`.
5. Premier modèle (v1) : pas de champion, seuls les points 1 à 3 s'appliquent.

**Décision (validée le 2026-12-16)** : **non-régression avec tolérance**. Avec ~50 pannes en validation, une amélioration stricte dépendrait surtout du bruit statistique ; la non-régression est la pratique champion/challenger la plus courante. Les seuils absolus et les limites de ressources seront fixés après les premières expériences et **figés avant les scénarios de démonstration**.

**Aucun résultat n'est garanti à l'avance.** Les scénarios A et B ne seront acceptés que si leurs métriques réelles respectent la règle, et le scénario D ne sera refusé que si ses métriques réelles la violent. Le scénario D est conçu pour être peu performant, mais sa décision dépendra des valeurs mesurées.

## 9. Ressources et coûts (estimations, **non mesurées**)

Les valeurs ci-dessous sont des **ordres de grandeur** qui seront **remplacés par les mesures réelles de la phase 4**.

| Élément | Estimation provisoire | Base |
|---|---|---|
| Artefact RF (100 arbres, profondeur 5 à 8) | < 5 Mo | Arbres peu profonds |
| Mémoire du pod API | 150 à 300 Mo | Python + pandas + sklearn + FastAPI |
| Requests / limits K8s provisoires | `cpu: 100m / 500m`, `memory: 256Mi / 512Mi` | À ajuster sur les mesures |
| EC2 pour K3s + MLflow + Prometheus + Grafana | 2 vCPU / 4 Go (famille t3.medium) | 2 Go est trop juste pour toute la stack |
| S3 | Quelques dizaines de Mo | Coût négligeable |

Le coût EC2 sera chiffré avec l'**AWS Pricing Calculator** pour la région choisie et la durée réelle de la démonstration. Il faudra aussi vérifier les conditions de l'offre gratuite AWS du compte utilisé. **Recommandation** : détruire l'infrastructure (`terraform destroy`) hors des périodes de démonstration.

Les benchmarks de la phase 4 seront mesurés sur mon PC (i7-12850HX), **puis** dans un conteneur Docker limité (`--cpus=0.5 --memory=512m`) pour approcher un pod. Ces deux contextes seront clairement distingués d'une mesure faite sur EC2.

## 10. Répartition précise des responsabilités

| Domaine | Doua (ML & MLOps) | Imane (DevOps & Cloud) | Interface |
|---|---|---|---|
| Données | Téléchargement, validation, splits, D1/D2, DVC | Bucket S3 (Terraform) | Nom du bucket, préfixes, rôle IAM |
| Modèle | Comparaison, C1/C2, artefact + métadonnées | — | `model.joblib` + `metadata.json` |
| API | FastAPI, schémas, erreurs, `/metrics` | Frontend | Contrats JSON, CORS (origines autorisées) |
| Tests | Unit + intégration, `coverage.xml` | E2E Playwright, Quality Gate | Commandes `pytest`, chemin du fichier de couverture |
| Docker | Commande de lancement, port, variables d'env., chemin du modèle | Dockerfile, Docker Hub | `docs/DEVOPS_HANDOFF.md` |
| CI/CD | `ct.yml`, `promote.py`, `package.py`, `smoke_test.py` | CI global, `cd.yml` reusable, rollback | Contrat CT→CD (§7.3) |
| MLflow | Logging, registry, alias champion | Hébergement du serveur (pod K3s ou EC2), TLS, auth | URL, secret d'authentification, bucket d'artefacts |
| Monitoring | Métriques Prometheus et PromQL proposées | Prometheus, Grafana, Alertmanager | Noms des métriques, règle « ≥ 5 rejets / 1 min » |
| Infra | Requests/limits mesurés | Terraform, EC2, K3s, sondes | `/health` = liveness, `/ready` = readiness |

## 11. Stratégie Git

- `main` (production, protégée) ← `develop` (intégration) ← `feature/*`.
- Ordre de mes branches : `feature/data-preparation` → `feature/ml-training` → `feature/backend-api` → `feature/ml-tests` → `feature/dvc-mlflow` → `feature/continuous-training` → `feature/model-card`. Les scénarios A, B, C et D auront chacun une branche dédiée (`scenario/a-dataset-d2`, etc.).
- Conventional Commits (`feat(ml): ...`, `test(api): ...`, `ci(ct): ...`).
- **Je ne pousse aucun commit, ne crée aucune PR et ne fusionne rien sans ton autorisation explicite.**
- À proposer à Imane : protection de `main` et `develop` (PR obligatoire, checks requis, aucun push direct).

## 12. Planning révisé : 8 jours, travail en parallèle

> **Mise à jour du 2026-12-17 : application web complète et nouvelle répartition.**
> Doua prend en charge toute l'application web (frontend React + TypeScript + Tailwind et backend FastAPI), en plus du ML et du MLOps ; Imane garde le DevOps & Cloud. Le développement complet du backend et du frontend est intercalé **avant** la finalisation du MLOps. Les phases 0 à 4 sont inchangées ; la suite est renumérotée :
>
> | Phase | Contenu |
> |---|---|
> | 5 | Backend FastAPI : prédiction, historique (SQLAlchemy/SQLite), statistiques, Model Card, performances, santé, `/metrics` de base, erreurs, logs JSON |
> | 6 | Socle frontend (Vite, React, TypeScript, Tailwind, routage, client API) ; pages Dashboard et System Health |
> | 7 | Pages Prediction et Prediction History |
> | 8 | Pages Model Performance et Model Information |
> | 9 | Tests backend + frontend, exécution complète en local, handoff frontend |
> | 10 | DVC (remote S3 fourni par Imane) |
> | 11 | MLflow : tracking et Model Registry |
> | 12 | Continuous Training, promotion, packaging, contrat CT → CD |
> | 13 | Instrumentation Prometheus complète, Model Card dynamique |
> | 14 | Scénarios A, B, C, D, preuves, rapport |
>
> Le tableau de la piste Doua ci-dessous conserve l'ancienne numérotation (historique de la décision du 2026-12-16).

La première estimation (≈ 17,5 jours en séquentiel) a été ramenée à **8 jours** à la demande de Doua (2026-12-16). Trois leviers rendent cette durée possible :
- Doua et Imane travaillent **en parallèle**.
- Le contrat d'interface (`docs/DEVOPS_HANDOFF.md`) est livré **dès le jour 1**, pour qu'Imane n'attende pas la fin de la partie ML.
- Les exigences **obligatoires** passent en premier (J1 à J4). Les **bonus** CT et monitoring suivent (J5 à J8).

Les dates exactes seront recalées dès que la date de rendu sera connue.

### Piste Doua (ML & MLOps)

| Jour | Phases | Livrable de fin de journée | Priorité |
|---|---|---|---|
| J1 | 1 + 2 | Environnement vérifié ; dataset téléchargé, EDA, validation, splits figés (D1, réserve, validation, test) | Obligatoire |
| J2 | 3 + 4 | LR / RF / XGB comparés, C1 entraîné, artefact + `metadata.json`, benchmark mesuré, **requests/limits réels envoyés à Imane** | Obligatoire |
| J3 | 5 | API FastAPI complète (6 routes, erreurs 4xx, `/model-card`, `/metrics` de base), `examples/` | Obligatoire |
| J4 | 6 | Tests unitaires + intégration, couverture ≥ 90 %, `coverage.xml` ; **intégration Docker/Linux avec Imane** | Obligatoire |
| J5 | 7 + 8 | DVC (remote S3 si prêt, sinon remote local temporaire), MLflow tracking + registry (local, puis serveur distant) | Bonus CT |
| J6 | 9 + 10 | `ct.yml`, `promote.py`, `package.py`, `smoke_test.py` ; **seuils de promotion figés** | Bonus CT |
| J7 | 11 + 12 | Instrumentation Prometheus complète, PromQL, règle d'alerte ; v1 déployée de bout en bout | Bonus monitoring |
| J8 | 13 | Scénarios A, B, C, D réels ; preuves, captures, rapport | Démonstration |

### Piste Imane (suggestion, à ajuster par Imane)

| Jour | Travail suggéré | Ce dont Imane a besoin de Doua |
|---|---|---|
| J1-J2 | Repo GitHub + protections, Terraform (EC2, S3, rôle OIDC), K3s | Besoins S3/IAM (handoff §8) |
| J3 | Frontend | Contrats JSON (handoff §4), disponibles dès J1 |
| J4 | Dockerfile, CI, SonarQube Cloud | Commandes de lancement et de tests, `coverage.xml` |
| J5 | Serveur MLflow sur K3s (volume persistant, auth, HTTPS) | Besoins MLflow (handoff §9) |
| J6 | `cd.yml` reusable, rollback | Contrat CT→CD (handoff §10), `smoke_test.py` |
| J7 | Prometheus, Grafana, Alertmanager | Noms des métriques et PromQL (handoff §11) |
| J8 | Tests E2E Playwright, démonstration | API déployée |

### Chemin critique

| Élément | Responsable | Nécessaire au plus tard | Repli si en retard |
|---|---|---|---|
| Repo GitHub public créé | Imane / Doua | J1 | Dépôt local, publication plus tard |
| Bucket S3 + rôle OIDC (eu-west-3) | Imane | J5 | Remote DVC local temporaire |
| Serveur MLflow distant | Imane | J6 | MLflow local (démonstration du CT moins complète) |
| `cd.yml` reusable | Imane | J6 | Démonstration CT jusqu'au Model Registry seulement |
| Docker Desktop fonctionnel ou CI Linux | Doua / Imane | J4 | Vérification Linux dans GitHub Actions |

## 13. Checklist des livrables (partie Doua)

- [ ] `README.md` (partie ML/MLOps) + `docs/PHASE_0_ARCHITECTURE.md`
- [ ] `notebooks/01_eda.ipynb` + figures `reports/figures/`
- [ ] `ml/validate_data.py` + rapport de validation
- [ ] Splits figés et versionnés par DVC (D1, D2, validation, test)
- [ ] Comparaison LR / RF / XGB documentée avec métriques réelles
- [ ] `params.yaml` (C1), `promotion_policy.yaml` (seuils figés avant A/B)
- [ ] `models/model.joblib` + `metadata.json`
- [ ] `reports/benchmark/` : latence p50/p95, mémoire, taille, CPU (mesurés)
- [ ] API FastAPI (6 routes) + `examples/` requêtes valides/invalides
- [ ] Tests unitaires + intégration, `coverage.xml`, couverture ≥ 90 % sur les modules critiques
- [ ] Scénario de démonstration « test volontairement en échec » dans une PR
- [ ] `dvc.yaml`, `dvc.lock` (exécution réelle), fichiers `.dvc`, remote S3
- [ ] Runs MLflow, Model Registry, alias `champion`
- [ ] `.github/workflows/ct.yml` + contrat CT→CD
- [ ] `/model-card` dynamique
- [ ] `/metrics` + PromQL + règle d'alerte proposée
- [ ] `docs/DEVOPS_HANDOFF.md`
- [ ] `docs/EVIDENCE.md` : action, attendu, observé, commande, commit, PR, run, capture
- [ ] Scénarios v1, A, B, C, D réalisés et documentés honnêtement

## 14. Risques techniques identifiés

| # | Risque | Impact | Mitigation |
|---|---|---|---|
| R1 | Python 3.14 par défaut | Installation qui échoue | venv créé explicitement avec `py -3.12` |
| R2 | Environ 50 pannes en validation | Métriques bruitées, promotion instable | Tolérances, Average Precision, IC bootstrap dans le rapport |
| R3 | A ou B sans amélioration | Scénario « raté » | Règle figée avant A/B, résultat réel documenté, champion conservé |
| R4 | Noms de colonnes avec `[ ]` | XGBoost plante | Renommage snake_case dans `prepare` |
| R5 | Versions sklearn différentes entre entraînement et service | joblib illisible ou prédictions différentes | Versions identiques épinglées, vérification au chargement via `metadata.json` |
| R6 | Fuite de la cible (TWF…RNF, ID) | Modèle artificiellement parfait | Liste interdite dans `features.py` + test unitaire |
| R7 | Utilisation involontaire du test | Évaluation biaisée | Test absent de `dvc.yaml`, script final séparé, test unitaire |
| R8 | Double déclenchement CT et CI/CD sur un même merge | Deux déploiements concurrents | Groupes `concurrency`, CI/CD sans déploiement si le CT est déclenché |
| R9 | Modèle refusé déployé par erreur | Régression en production | Quadruple garde (§7.3) |
| R10 | Serveur MLflow indisponible ou exposé publiquement | CT bloqué ou fuite | Échec « fermé » (aucun déploiement), auth + TLS, secrets GitHub |
| R11 | Erreurs 422 non comptées | Alerte « ≥ 5 rejets » inopérante | Handler `RequestValidationError` qui incrémente le compteur |
| R12 | Multi-workers Uvicorn | Métriques Prometheus incohérentes | 1 worker par pod, réplicas K8s |
| R13 | Probabilités non calibrées | Sur-interprétation | Libellé « score de risque », Brier + courbe de fiabilité |
| R14 | Fins de ligne CRLF/LF | Diffs parasites, scripts shell cassés | `.gitattributes` (`* text=auto eol=lf`) |
| R15 | Infra AWS oubliée allumée | Coût | `terraform destroy` hors démo, alerte budget AWS (Imane) |
| R16 | Fuite de secrets (repo public) | Sécurité | OIDC, `.env` ignoré, scan des secrets GitHub, jamais d'`echo` de secret |
| R17 | Docker Desktop en erreur au démarrage (constaté le 2026-12-16) / `gh` absent | Pas de vérification Linux locale | Vérification Linux reportée à l'intégration (Docker réparé ou GitHub Actions) ; PR via l'interface web |
| R18 | MLflow 3.18 sérialise les modèles sklearn avec **skops**, qui refuse `sklearn.tree._tree.Tree` par défaut (constaté en phase 1) | `log_model` échoue pour RandomForest et XGBoost | Déclarer `skops_trusted_types=["sklearn.tree._tree.Tree"]`, justifié car le modèle vient de notre propre pipeline |
| R19 | `starlette.testclient` avec `httpx` est déprécié (avertissement constaté en phase 1) | Tests d'API cassés lors d'une future mise à jour | Versions épinglées ; réévaluer en phase 6 |
| R20 | Signature MLflow inférée avec des colonnes entières (`rotational_speed`, `tool_wear`) | Rejet d'entrées valides de type `float` | Convertir ces colonnes en `float` avant l'entraînement et la journalisation (phase 8) |

## 15. Décisions validées (2026-12-16)

| # | Décision | Statut |
|---|---|---|
| 1 | **Python 3.12.10** dans un venv propre au projet (3.11 n'est pas installé) | Validé |
| 2 | Structure adaptée (§4) | Validé |
| 3 | Renommage des colonnes en snake_case | Validé |
| 4 | Splits figés : entraînement, validation et test. Validation et test restent versionnés par DVC pour la reproductibilité, mais **le test n'est jamais utilisé** pour la sélection ou la promotion | Validé |
| 5 | Promotion par **non-régression avec tolérance**, seuils figés après les premières expériences et avant les scénarios | Validé |
| 6 | Contrat CT→CD par **reusable workflow** | Validé |
| 7 | Alias `champion` mis à jour **seulement** après un déploiement réussi et des smoke tests validés | Validé |
| 8 | MLflow sur K3s, artefacts sur S3 | **Provisoire**, à confirmer avec Imane selon les ressources |
| 9 | Région AWS **eu-west-3 (Paris)** | Validé |
| 10 | Authentification AWS par **GitHub Actions OIDC** | Validé |
| 11 | Planning de **8 jours** en parallèle (§12) | Validé |

**Informations encore attendues**, non bloquantes pour le développement local : date de rendu, compte GitHub propriétaire du dépôt, compte AWS.

**Règles de travail rappelées** : aucune ressource AWS payante, aucune publication GitHub (push, PR, merge) sans autorisation explicite de Doua, et aucune modification de la configuration globale de la machine.
