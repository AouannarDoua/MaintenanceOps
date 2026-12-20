# MaintenanceOps — Journal de preuves DevOps & Cloud

**Étudiante responsable de la partie DevOps & Cloud :** Imane Berrada  
**Binôme :** Doua Aouannar, application web, ML et MLOps  
**Projet :** MaintenanceOps  
**Début du journal :** 19 décembre 2026

Ce document est rempli au fur et à mesure de la réalisation. Chaque étape contient l'objectif, les actions réalisées, les commandes utilisées, le résultat obtenu, les captures d'écran et une interprétation réutilisable dans le rapport final.

Règles suivies pendant le travail :

- les parties déjà réalisées par Doua ne sont pas modifiées ;
- seuls de nouveaux fichiers DevOps, d'infrastructure et de documentation sont ajoutés ;
- aucun commit Git n'est fait sans l'accord explicite d'Imane ;
- un résultat n'est marqué comme réussi qu'après vérification réelle.

## Vue d'ensemble des étapes

| Étape | Travail | État | Captures prévues |
|---|---|---|---|
| 0 | État initial du projet cloné | Vérifié le 19/12/2026 | VS Code, branche et arborescence |
| 1 | Génération locale des données, du modèle et du bundle | Réalisée et vérifiée le 20/12/2026 | Sortie de chaque commande, captures reportées |
| 2 | Docker backend, frontend Nginx et Docker Compose | Réalisé et vérifié le 20/12/2026 sur le port frontend 8081 | Application, prédiction, historique, performance, santé système |
| 3 | GitHub Actions CI | Workflow créé, exécution en attente d'un commit approuvé | Workflow et exécution verte |
| 4 | SonarQube Cloud | Configuration créée, compte et variables à configurer | Projet, Quality Gate et couverture |
| 5 | Tests E2E Playwright | Réalisés et réussis le 20/12/2026, 8 sur 8 | Rapport HTML et traces |
| 6 | Registre d'images GHCR | Workflow de publication créé, exécution en attente d'un commit approuvé | Images, tags et digests |
| 7 | Terraform et AWS | Code Terraform créé, aucun apply et aucune dépense | Plan, apply et ressources AWS |
| 8 | K3s, CD, smoke tests et rollback | Manifestes et workflow CD créés, déploiement en attente d'AWS et du registre | Pods, services, ingress, déploiement, rollback |
| 9 | Prometheus, Grafana et Alertmanager | Manifestes et dashboard créés, déploiement en attente de K3s | Cibles Prometheus, dashboard, alerte |
| 10 | Documentation et démonstration | À réaliser | URL publique et preuves finales |

---

## Étape 0 — État initial du projet

### Objectif

Vérifier le projet déjà cloné sur le PC et identifier précisément le travail DevOps restant, sans toucher à l'application réalisée par Doua.

### Vérifications effectuées le 19 décembre 2026

- Projet présent dans `C:\Users\PC\Desktop\devproj\MaintenanceOps`.
- Branche locale observée : `feature/frontend`.
- Frontend React et backend FastAPI déjà réalisés.
- Document de passation lu : `docs/DEVOPS_HANDOFF.md`.
- Aucun Dockerfile, workflow GitHub Actions, fichier Terraform, test Playwright, configuration SonarQube, Prometheus ou Grafana n'était présent.
- Les dossiers locaux `data/` et `models/` étaient vides et le dossier `bundle/` absent.
- Les routes liées au modèle répondaient 503 parce que le bundle n'avait pas encore été généré localement.

### Captures à ajouter

- `screenshots/00-01-vscode-projet-clone.png` : projet ouvert dans VS Code avec l'arborescence visible.
- `screenshots/00-02-git-branche-etat.png` : sortie de `git branch --show-current` et `git status --short`.

### Interprétation pour le rapport

L'application et le modèle constituent la partie déjà réalisée par Doua. La partie d'Imane consiste à industrialiser cette application : conteneurisation, intégration continue, qualité, tests de bout en bout, publication des images, infrastructure cloud, déploiement Kubernetes, livraison continue et supervision.

---

## Étape 1 — Génération locale du bundle du modèle

### Objectif

Produire localement l'artefact que l'image Docker du backend doit embarquer. Le fichier `models/metadata.json` ne doit jamais être créé manuellement : il est produit par l'entraînement.

### Commandes à exécuter une par une dans le terminal VS Code

```powershell
cd C:\Users\PC\Desktop\devproj\MaintenanceOps
.\.venv\Scripts\Activate.ps1
python -m ml.download_data
python -m ml.split_data
python -m ml.build_training_set --version D1
python -m ml.validate_data --stage all
python -m ml.prepare_data
python -m ml.train
python -m ml.evaluate --no-figures
python -m ml.package
```

Après chaque commande, prendre une capture de la sortie et vérifier qu'aucune erreur n'est présente avant de continuer.

### Captures à ajouter

- `screenshots/01-01-download-data.png`
- `screenshots/01-02-split-data.png`
- `screenshots/01-03-build-training-set-d1.png`
- `screenshots/01-04-validate-data.png`
- `screenshots/01-05-prepare-data.png`
- `screenshots/01-06-train.png`
- `screenshots/01-07-evaluate.png`
- `screenshots/01-08-package-bundle.png`
- `screenshots/01-09-dossier-bundle.png`

### Résultat

Réalisé le 20 décembre 2026 dans le terminal VS Code d'Imane et vérifié fichier par fichier : dataset brut de 522048 bytes, splits D1 4900, réserve 2100, validation 1500 et test 1500, toutes les validations passées, modèle C1 Random Forest entraîné sur D1, évaluation F1 macro 0,7705, recall 0,8235 et AP 0,8087, puis bundle créé avec ses sept fichiers. Les captures de cette étape sont reportées à la demande d'Imane.

---

## Étape 2 — Docker et Docker Compose

### Objectif

Conteneuriser le backend FastAPI et le frontend React, puis lancer l'ensemble localement avec Docker Compose.

### Fichiers créés le 19 décembre 2026

- `Dockerfile` : image backend Python 3.12 slim, dépendances de service uniquement, code `app/` et `ml/`, bundle du modèle embarqué, utilisateur non-root, healthcheck et Uvicorn avec un worker.
- `.dockerignore` : réduction et sécurisation du contexte de build backend.
- `frontend/Dockerfile` : build multi-étapes Node 24 puis image Nginx contenant uniquement les fichiers statiques.
- `frontend/nginx.conf` : fallback React Router, cache des assets, proxy `/api` vers le service `api:8000` avec suppression du préfixe.
- `frontend/.dockerignore` : exclusion de `node_modules`, `dist`, couverture et fichiers d'environnement locaux.
- `docker-compose.yml` : services `api` et `frontend`, volume persistant pour l'historique SQLite, healthcheck `/ready` et démarrage du frontend après disponibilité de l'API.

Aucun fichier de l'application réalisée par Doua n'a été modifié pendant cette étape.

### Commandes de vérification après génération du bundle

```powershell
docker compose config
docker compose build
docker compose up -d
docker compose ps
docker compose logs --tail=100
python scripts/smoke_test.py --frontend-url http://localhost:8080
```

Application attendue : `http://localhost:8080`  
API directe : `http://localhost:8000/health`, `http://localhost:8000/ready`, `http://localhost:8000/docs`

### Captures à ajouter

- `screenshots/02-01-vscode-fichiers-docker.jpg` : capture réelle de VS Code prise le 19 décembre 2026, montrant le projet MaintenanceOps et les nouveaux fichiers DevOps dans l'arborescence.

![Fichiers Docker et DevOps dans VS Code](screenshots/02-01-vscode-fichiers-docker.jpg)
- `screenshots/02-02-docker-compose-config.png` : à ajouter plus tard.
- `screenshots/02-03-docker-compose-build.png` : à ajouter plus tard.
- `screenshots/02-04-docker-compose-ps.png` : à ajouter plus tard.
- `screenshots/02-05-dashboard-docker.png` : dashboard opérationnel, modèle chargé et première prédiction stockée.
- `screenshots/02-06-prediction-docker.png` : prédiction Failure risk avec score 0,566, stockée comme numéro 2.
- `screenshots/02-07-historique-docker.png` : historique des deux prédictions et export CSV.
- `screenshots/02-08-performance-docker.png` : métriques de validation et matrice de confusion.
- `screenshots/02-09-seuil-calibration-docker.png` : balayage du seuil et calibration.
- `screenshots/02-10-comparaison-modeles-docker.png` : comparaison des modèles et étude d'évaluation.
- `screenshots/02-11-model-card-docker.png` : identité, traçabilité et configuration du modèle chargé.
- `screenshots/02-12-limites-promotion-docker.png` : limites, politique de promotion et versions.
- `screenshots/02-13-system-health-docker.png` : API Alive, Ready, modèle Loaded et base SQLite Reachable.
- `screenshots/02-14-smoke-test-docker.png` : à ajouter après exécution du smoke test.

![Dashboard MaintenanceOps sous Docker](screenshots/02-05-dashboard-docker.png)

![Prédiction MaintenanceOps sous Docker](screenshots/02-06-prediction-docker.png)

![Santé système MaintenanceOps sous Docker](screenshots/02-13-system-health-docker.png)

### Résultat

Réalisé le 20 décembre 2026. La configuration Compose a été validée, les images API et frontend ont été construites, puis les conteneurs ont démarré. Le port 8080 du PC étant déjà occupé, le frontend a été lancé sur le port 8081 avec `FRONTEND_PORT=8081`, sans modifier les fichiers du projet. L'API est Healthy, le dashboard est Operational, le modèle C1 est chargé, deux prédictions réelles ont été stockées dans SQLite et la page System Health confirme Alive, Ready, Loaded et Reachable. Le smoke test contre `http://localhost:8081` a ensuite passé ses onze contrôles : frontend, fallback SPA, health, ready, cohérence Model Card, schéma d'entrée, rejet 422, prédiction valide stockée comme numéro 3, export CSV et performances.

### Interprétation pour le rapport

Le backend et le frontend sont séparés en deux images. Le modèle est intégré à l'image backend afin que chaque déploiement serve une version identifiée et vérifiée du modèle. Nginx sert le frontend et transmet les appels `/api` au backend, ce qui conserve la même origine dans le navigateur et évite une configuration CORS en production.

---

## Étape 3 — GitHub Actions CI

### Objectif

Vérifier automatiquement le backend, le frontend et les images Docker à chaque push sur `main`, `develop` ou une branche `feature/**`, ainsi qu'à chaque pull request.

### Fichier créé le 19 décembre 2026

- `.github/workflows/ci.yml`

### Jobs du workflow

1. **Backend tests and coverage** : Python 3.12, installation de `requirements-dev.txt`, Ruff, contrôle du formatage, Pytest avec couverture XML.
2. **Frontend checks and coverage** : Node.js 24, `npm ci`, ESLint, Prettier, TypeScript, Vitest avec couverture et build de production.
3. **Build Docker images** : génération déterministe du bundle D1 dans le runner, construction des images API et frontend, démarrage Docker Compose, attente de `/ready`, smoke tests à travers le frontend, puis arrêt et nettoyage.
4. **SonarQube Cloud analysis** : analyse de qualité lorsque les variables GitHub Sonar sont configurées.

### Captures à ajouter

- `screenshots/03-01-vscode-workflow-ci.png`
- `screenshots/03-02-github-actions-jobs.png`
- `screenshots/03-03-backend-tests-coverage.png`
- `screenshots/03-04-frontend-checks-coverage.png`
- `screenshots/03-05-docker-build-smoke-test.png`

### Résultat

Workflow créé localement. Il ne pourra être exécuté sur GitHub qu'après un commit et un push approuvés par Imane.

### Interprétation pour le rapport

La CI transforme les vérifications manuelles en contrôles automatiques reproductibles. Une modification qui casse les tests, le typage, le formatage, le build ou le démarrage Docker est détectée avant le déploiement.

---

## Étape 4 — SonarQube Cloud

### Objectif

Mesurer la qualité du code backend et frontend et suivre la couverture de tests dans SonarQube Cloud.

### Fichier créé le 19 décembre 2026

- `sonar-project.properties`

### Configuration

- Sources analysées : `app`, `ml`, `scripts`, `frontend/src`.
- Tests : `tests` et tests Vitest du frontend.
- Couverture Python : `coverage.xml`.
- Couverture frontend : `frontend/coverage/lcov.info`.
- Organisation et clé du projet : variables GitHub `SONAR_ORGANIZATION` et `SONAR_PROJECT_KEY`.
- Jeton d'analyse : secret GitHub `SONAR_TOKEN`, jamais écrit dans le dépôt.

### Captures à ajouter

- `screenshots/04-01-sonarqube-projet.png`
- `screenshots/04-02-sonarqube-quality-gate.png`
- `screenshots/04-03-sonarqube-couverture.png`
- `screenshots/04-04-github-variables-sonar.png` sans afficher la valeur du secret.

### Résultat

Configuration créée. Création du projet SonarQube Cloud et configuration GitHub en attente.

---

## Étape 5 — Tests E2E Playwright

### Objectif

Vérifier l'application complète dans un vrai navigateur, à travers le frontend Nginx et le proxy `/api`, comme le ferait un utilisateur.

### Fichiers créés le 19 décembre 2026

- `e2e/package.json`
- `e2e/playwright.config.ts`
- `e2e/tests/maintenanceops.spec.ts`
- `e2e/README.md`
- `e2e/.gitignore`

Le dossier `e2e/` est indépendant : aucun fichier de l'application de Doua n'a été modifié.

### Scénarios

- dashboard et état opérationnel ;
- navigation vers les six pages ;
- rejet d'une prédiction invalide ;
- prédiction valide avec les valeurs de référence et stockage ;
- historique et export CSV ;
- performances et informations du modèle ;
- santé du système ;
- `/api/health`, `/api/ready` et `/api/metrics` à travers le proxy.

Le job Docker de GitHub Actions lance aussi Playwright contre Docker Compose et conserve le rapport HTML en artefact.

### Commandes locales

```powershell
docker compose up -d --build
cd e2e
npm install
npx playwright install chromium
npm test
npm run report
```

### Captures à ajouter

- `screenshots/05-01-vscode-tests-playwright.png`
- `screenshots/05-02-playwright-execution.png`
- `screenshots/05-03-playwright-rapport-html.png` : rapport HTML Playwright, 8 tests réussis, 0 échec, durée totale 6,8 secondes.

![Rapport HTML Playwright](screenshots/05-03-playwright-rapport-html.png)

### Résultat

Réalisé le 20 décembre 2026 contre l'application Docker sur `http://localhost:8081`. Premier passage : 7 tests réussis et 1 échec dans le test de navigation, car le nom de lien `Prediction` correspondait aussi à `Prediction History`. Le test a été corrigé avec une correspondance exacte du nom, sans modifier l'application de Doua. Deuxième passage : 8 tests réussis sur 8 en 6,8 secondes.

---

## Étape 8 — Manifestes Kubernetes pour K3s

### Fichiers créés le 19 décembre 2026

- `deploy/k8s/base/namespace.yaml`
- `deploy/k8s/base/api.yaml`
- `deploy/k8s/base/frontend.yaml`
- `deploy/k8s/base/ingress.yaml`
- `deploy/k8s/base/kustomization.yaml`
- `deploy/README.md`

### Décisions

- API : un réplica, stratégie `Recreate`, PVC de 1Gi pour SQLite, sondes `/ready` et `/health`, ressources issues des mesures de Doua, utilisateur non-root et système de fichiers racine en lecture seule.
- Frontend : deux réplicas, rolling update sans indisponibilité, Nginx non privilégié sur le port 8080.
- Service backend nommé `api` pour respecter le proxy Nginx `/api` vers `api:8000`.
- Ingress Traefik préparé ; le domaine et TLS seront ajoutés lorsque le DNS réel sera connu.

### Captures à ajouter

- `screenshots/08-01-vscode-manifestes-kubernetes.png`
- `screenshots/08-02-kubectl-get-pods.png`
- `screenshots/08-03-kubectl-services-ingress.png`
- `screenshots/08-04-application-k3s.png`
- `screenshots/08-05-rollback.png`

### Résultat

Manifestes créés localement. Application sur K3s en attente du registre d'images et de l'infrastructure AWS.

---

## Étape 9 — Prometheus, Grafana et Alertmanager

### Fichiers créés le 19 décembre 2026

- `deploy/k8s/monitoring/prometheus.yaml`
- `deploy/k8s/monitoring/alertmanager.yaml`
- `deploy/k8s/monitoring/grafana.yaml`
- `deploy/k8s/monitoring/kustomization.yaml`

### Supervision préparée

- Prometheus collecte `api:8000/metrics` toutes les 15 secondes et conserve sept jours de données.
- Alertes : API inaccessible, modèle non chargé, au moins cinq prédictions invalides en une minute, échec de stockage de l'historique.
- Grafana est provisionné automatiquement avec la source Prometheus et un dashboard MaintenanceOps : modèle chargé, requêtes HTTP, latence p95, prédictions par classe, score moyen et prédictions invalides.
- Le mot de passe administrateur Grafana sera créé comme Secret Kubernetes hors Git.

### Captures à ajouter

- `screenshots/09-01-prometheus-targets.png`
- `screenshots/09-02-grafana-dashboard.png`
- `screenshots/09-03-alertmanager-alerte.png`

### Résultat

Manifestes et dashboard créés localement. Déploiement et test d'alerte en attente de K3s.

---

## Étape 6 — Publication des images dans GHCR

### Fichier créé le 20 décembre 2026

- `.github/workflows/publish-images.yml`

### Fonctionnement préparé

- Déclenchement après une CI verte sur `main`, ou manuellement.
- Régénération déterministe du bundle D1 dans le runner.
- Publication des images API et frontend dans GitHub Container Registry avec le SHA Git comme tag et `latest` sur `main`.
- Digests immuables écrits dans le résumé GitHub Actions pour être utilisés par le CD.

### Captures à ajouter plus tard

- `screenshots/06-01-ghcr-images.png`
- `screenshots/06-02-ghcr-digests.png`

### Résultat

Workflow créé et syntaxe YAML vérifiée localement. Aucune image publiée : un commit et un push approuvés par Imane sont encore nécessaires.

---

## Étape 7 — Terraform et AWS

### Fichiers créés le 20 décembre 2026

- `infra/terraform/versions.tf`
- `infra/terraform/variables.tf`
- `infra/terraform/main.tf`
- `infra/terraform/github_oidc.tf`
- `infra/terraform/outputs.tf`
- `infra/terraform/terraform.tfvars.example`
- `infra/terraform/README.md`
- `infra/terraform/.gitignore`

### Infrastructure préparée

- Région `eu-west-3`, VPC et sous-réseau public.
- Instance EC2 Ubuntu 24.04, `t3.large` par défaut pour 8 Gio de RAM, volume gp3 chiffré de 30 Gio, IMDSv2 obligatoire et installation K3s au démarrage.
- IP publique stable, HTTP et HTTPS publics, SSH restreint aux CIDR déclarés.
- Bucket S3 privé, versionné et chiffré pour `dvc/`, `mlflow/` et `releases/`.
- Rôles IAM GitHub OIDC séparés pour CT et CD, sans clé AWS stockée dans GitHub.

### Captures à ajouter plus tard

- `screenshots/07-01-terraform-plan.png`
- `screenshots/07-02-terraform-apply.png`
- `screenshots/07-03-aws-ec2-k3s.png`
- `screenshots/07-04-aws-s3-artefacts.png`

### Résultat

Code Terraform créé. Aucun `terraform apply`, aucune ressource AWS créée et aucune dépense engagée. Le compte AWS, le budget, la clé SSH, l'IP autorisée et le nom de bucket restent à valider avant le plan réel.

---

## Étape 8 bis — CD, smoke test et rollback

### Fichier créé le 20 décembre 2026

- `.github/workflows/cd.yml`

### Fonctionnement préparé

- Workflow réutilisable appelé seulement pour un modèle accepté, avec version, run MLflow, URI S3, SHA-256 du bundle, commit et images par digest.
- Authentification AWS par OIDC, vérification du checksum du bundle dans S3.
- Déploiement sur le nœud K3s via AWS SSM, sans clé SSH dans GitHub.
- Attente des rollouts Kubernetes, puis smoke test sur l'URL publique.
- En cas d'échec, `kubectl rollout undo` sur l'API et le frontend, puis attente du retour à l'état stable.
- Concurrence `production-deploy` pour empêcher deux déploiements simultanés.

### Captures à ajouter plus tard

- `screenshots/08-06-github-cd.png`
- `screenshots/08-07-smoke-test-production.png`
- `screenshots/08-08-rollback-production.png`

### Résultat

Workflow créé et syntaxe YAML vérifiée localement. Déploiement réel en attente des images GHCR, de l'infrastructure AWS, du domaine et des variables GitHub.

---

## Captures reportées

À la demande d'Imane le 20 décembre 2026, les captures d'écran supplémentaires sont laissées pour plus tard. Les noms de captures prévus restent dans ce journal afin de les reprendre étape par étape sans perdre le fil.
