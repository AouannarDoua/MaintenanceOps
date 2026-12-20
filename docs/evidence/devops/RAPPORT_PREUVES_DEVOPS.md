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
| 3 | GitHub Actions CI | Réalisée et réussie le 20/12/2026, commit dd272e9, 6 min 53 s | Workflow et exécution verte |
| 4 | SonarQube Cloud | Réalisé le 20/12/2026, Quality Gate Passed sur feature/devops-cloud | Projet, Quality Gate et couverture globale |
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

- `screenshots/03-01-vscode-workflow-ci.png` : à ajouter plus tard.
- `screenshots/03-02-github-actions-ci-success.png` : premier run CI GitHub Actions réussi sur `feature/devops-cloud`, commit `dd272e9`, durée totale 6 minutes 53 secondes.

![GitHub Actions CI réussie](screenshots/03-02-github-actions-ci-success.png)
- `screenshots/03-03-backend-tests-coverage.png`
- `screenshots/03-04-frontend-checks-coverage.png`
- `screenshots/03-05-docker-build-smoke-test.png`

### Résultat

Réalisé le 20 décembre 2026 après accord d'Imane pour créer la branche `feature/devops-cloud`, committer uniquement les fichiers DevOps et pousser la branche. Premier run CI GitHub Actions réussi sur le commit `dd272e9`, durée totale 6 minutes 53 secondes et 3 artefacts : Backend tests and coverage réussi en 2 minutes 47 secondes, Frontend checks and coverage réussi en 40 secondes avec 70 tests Vitest réussis, Docker, smoke tests and Playwright E2E réussi en 3 minutes 42 secondes. Le job SonarQube Cloud analysis a été ignoré car les variables Sonar GitHub ne sont pas encore configurées.

### Interprétation pour le rapport

La CI transforme les vérifications manuelles en contrôles automatiques reproductibles. Une modification qui casse les tests, le typage, le formatage, le build ou le démarrage Docker est détectée avant le déploiement.

Pull request créée le 20 décembre 2026 : PR n°1, `feature/devops-cloud` vers `feature/frontend`, titre « feat(devops) : ajouter Docker, CI, E2E, Kubernetes, Terraform et monitoring », 1 commit, 48 fichiers et 2 962 ajouts. La base `feature/frontend` a été choisie pour limiter la PR au commit DevOps, car l'application complète n'est pas encore intégrée dans `develop` ou `main`. Les 8 checks GitHub de la PR sont verts : backend, frontend, Docker/smoke/Playwright et SonarQube, en événements push et pull_request, sans conflit avec la branche de base. Capture : `screenshots/03-06-pull-request-checks-verts.png`.

![Checks de la pull request verts](screenshots/03-06-pull-request-checks-verts.png)

Après accord d'Imane pour avancer vite, la PR n°1 a été mergée dans `feature/frontend` le 20 décembre 2026, commit de merge `cfd2265`, avec 12 checks verts au total et aucun conflit.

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

- `screenshots/04-01-sonarqube-projet.png` : à ajouter depuis SonarQube Cloud.
- `screenshots/04-02-github-actions-sonar-success.png` : deuxième attempt CI réussi avec le job SonarQube Cloud analysis en vert en 2 minutes 23 secondes.

![CI GitHub Actions avec SonarQube réussi](screenshots/04-02-github-actions-sonar-success.png)
- `screenshots/04-03-sonarqube-quality-gate.png` : Quality Gate Passed sur `feature/devops-cloud`, 0 nouvelle issue et 0,0 % de duplications.

![Quality Gate SonarQube Passed](screenshots/04-03-sonarqube-quality-gate.png)
- `screenshots/04-04-sonarqube-couverture.png` : à ajouter depuis SonarQube Cloud.
- `screenshots/04-05-github-variables-sonar.png` sans afficher la valeur du secret.

### Résultat

Réalisé le 20 décembre 2026. Projet SonarQube Cloud public MaintenanceOps créé sous l'organisation `berradaimane` avec la clé `berradaimane_maintenanceops`. Le secret GitHub `SONAR_TOKEN` et les variables `SONAR_ORGANIZATION` et `SONAR_PROJECT_KEY` ont été configurés sans écrire le jeton dans le dépôt. La CI a été relancée sur le commit `dd272e9` : attempt 2 réussi en 6 minutes 57 secondes, avec Backend 3 minutes 5 secondes, Frontend 33 secondes, Docker/smoke/Playwright 3 minutes 35 secondes et SonarQube Cloud analysis 2 minutes 23 secondes. Sur la branche analysée `feature/devops-cloud`, SonarQube Cloud affiche Quality Gate Passed, 0 nouvelle issue, 0 accepted issue, 0 security hotspot et 0,0 % de lignes dupliquées sur le nouveau code. La couverture du nouveau code n'est pas calculable faute de lignes nouvelles suffisantes dans cette première analyse de branche ; la couverture globale et les captures SonarQube restent à ajouter. SonarQube signale aussi 2 analysis warnings à examiner avant le rapport final.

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

## Étape 6 bis — Échec GHCR, correction et PR n°4

### Action

Après l'intégration du projet complet dans `main` par la PR n°3, la CI de `main` a réussi, puis le workflow de publication GHCR s'est déclenché automatiquement.

### Résultat attendu

Publication des images API et frontend dans GHCR, avec un tag égal au SHA du commit et les digests immuables dans le résumé GitHub Actions.

### Résultat observé

La première publication a échoué avant tout push d'image : GHCR refuse les majuscules dans les noms de dépôts d'images, et le propriétaire du dépôt est `AouannarDoua`. Aucune image et aucun digest n'ont été publiés, donc rien de cassé n'a été déployé.

La correction a été faite dans `.github/workflows/publish-images.yml` uniquement : une étape normalise le propriétaire en minuscules avant la construction des images API et frontend, et le résumé des digests utilise la même valeur. Commit `7b7caef`, branche `fix/ghcr-owner-lowercase`, pull request n°4 vers `develop` : https://github.com/AouannarDoua/MaintenanceOps/pull/4

### Capture

![PR n°4, correction GHCR, checks verts](screenshots/03-07-pull-request-4-checks-verts.png)

- Action : ouvrir la PR n°4 et déplier le détail des checks.
- Résultat attendu : quatre checks CI verts avant merge.
- Résultat observé : `All checks have passed`, 4 checks réussis, backend, frontend, Docker/smoke/Playwright et SonarQube.
- Lien : https://github.com/AouannarDoua/MaintenanceOps/pull/4

![PR n°4 mergée dans develop](screenshots/03-08-pull-request-4-mergee.png)

- Action : merger la PR n°4 après checks verts.
- Résultat attendu : correction intégrée dans `develop` sans conflit.
- Résultat observé : statut `Merged`, merge commit `e6ab3b4` dans `develop`, 4 checks passés.
- Lien : https://github.com/AouannarDoua/MaintenanceOps/pull/4

### Interprétation pour le rapport

Cet échec montre que la livraison est bloquée avant publication lorsqu'un nom d'image est invalide. La correction est minimale, testée par la CI complète, et passe par le même processus de branches et de pull requests que le reste du projet.

### PR n°5 vers main

![PR n°5, correction GHCR vers main](screenshots/03-09-pull-request-5-checks-verts.png)

![PR n°5, détail des 8 checks verts](screenshots/03-10-pull-request-5-checks-detail.png)

- Action : créer la PR n°5 de `develop` vers `main` et attendre la CI complète.
- Résultat attendu : checks verts avant merge vers `main`, sans conflit.
- Résultat observé : 8 checks réussis, CI sur push et CI sur pull request, backend, frontend, Docker/smoke/Playwright et SonarQube à chaque fois.
- Lien : https://github.com/AouannarDoua/MaintenanceOps/pull/5

![PR n°5 mergée dans main](screenshots/03-11-pull-request-5-mergee-main.png)

- Action : merger la PR n°5 après checks verts.
- Résultat attendu : correction GHCR intégrée dans `main`, déclenchement de la CI de `main` puis de la publication GHCR.
- Résultat observé : statut `Merged`, merge commit `2793f08` dans `main`, 8 checks passés.
- Lien : https://github.com/AouannarDoua/MaintenanceOps/pull/5

![CI de main verte après merge de la PR n°5](screenshots/03-12-ci-main-success.png)

- Action : laisser la CI se déclencher automatiquement sur le push de merge dans `main`.
- Résultat attendu : quatre jobs verts avant publication des images.
- Résultat observé : statut `Success`, durée totale 6 min 16 s, backend 2 min 28 s, frontend 47 s, Docker/smoke/Playwright 3 min 33 s, SonarQube 2 min 34 s, commit `2793f08` sur `main`.
- Lien : https://github.com/AouannarDoua/MaintenanceOps/actions/runs/50621897563

![Publication GHCR réussie](screenshots/06-01-ghcr-publication-success.png)

![Packages GHCR publics](screenshots/06-02-ghcr-packages.png)

- Action : laisser le workflow `Publish images` se déclencher après la CI verte de `main`.
- Résultat attendu : images API et frontend publiées dans GHCR avec le tag du commit et `latest`, digests immuables vérifiables.
- Résultat observé : statut `Success`, durée totale 3 min 12 s, job `Build and push GHCR images` vert en 3 min 3 s, commit `2793f08`. Deux packages publics visibles : `maintenanceops-api` et `maintenanceops-frontend`.
- Image API : `ghcr.io/aouannardoua/maintenanceops-api:2793f08edc0000e48b9bd3f528a3f105093318d8`, digest `sha256:30ce295e607339f3312cf5618b68d34b95aca3427c7f25aa7ec6783699308c17`.
- Image frontend : `ghcr.io/aouannardoua/maintenanceops-frontend:2793f08edc0000e48b9bd3f528a3f105093318d8`, digest `sha256:6552826c03f40dba16606c5ed9f3426d2af757bc1e7c2a24219faf345bedd6fc`.
- Les tags `latest` pointent sur les mêmes digests au moment de la vérification.
- Liens : https://github.com/AouannarDoua/MaintenanceOps/actions/runs/50622517446 et https://github.com/AouannarDoua?tab=packages

---

## Étape 7 — Compte AWS Free Plan

![Compte AWS créé, aucun projet pour le moment](screenshots/07-01-aws-compte-projets.png)

- Action : créer un nouveau compte AWS et choisir le plan gratuit avec crédits, sans passer au plan payant.
- Résultat attendu : accès à la console AWS pour préparer le déploiement Terraform et K3s sans paiement, dans la limite des crédits gratuits.
- Résultat observé : compte AWS ouvert au nom d'Imane, page des projets affichée avec le message indiquant qu'aucun projet n'existe encore et le bouton de création du premier projet. Aucune ressource déployée à ce stade.
- Lien : console AWS, page des projets après inscription.

---

## Étape 8 — Bascule Azure for Students et préparation du code

- Action : après l'échec répété du formulaire d'inscription AWS, basculer vers Azure for Students, offre étudiante avec crédit sans carte bancaire, puis préparer le code de déploiement Azure pendant le repos d'Imane.
- Résultat attendu : abonnement étudiant actif avec crédit confirmé, puis déploiement K3s sans aucun paiement.
- Résultat observé : la vérification académique Azure a renvoyé le message « Verification not allowed ». Le compte scolaire organisationnel du domaine de l'université n'est pas accepté en connexion directe à l'offre, et l'adresse scolaire utilisée pour la vérification correspond à un compte Microsoft personnel, ce qui bloque l'activation. L'abonnement et le crédit ne sont donc pas encore confirmés.
- Code préparé en attendant, nouveaux fichiers uniquement : `infra/terraform-azure/` (VM Ubuntu 24.04 avec K3s, réseau privé, IP publique statique, stockage privé DVC, MLflow et releases), `.github/workflows/cd-azure.yml` (déploiement par digest via Azure Run Command, smoke test, retour arrière automatique) et `docs/AZURE_DEPLOIEMENT.md` (guide en français). Le Terraform AWS d'origine est conservé comme historique.
- Validation : syntaxe YAML du workflow CD et du cloud-init vérifiée, accolades Terraform équilibrées. Capture du code préparé ci-dessous, prise à la demande d'Imane ; les captures du crédit, du budget et des plans Terraform seront prises lors de l'activation réelle.

![Code Azure préparé](screenshots/07-02-azure-code-prepare.png)

- Action : préparer le code Terraform Azure, le workflow CD Azure et le guide de déploiement.
- Résultat attendu : fichiers présents et relus sur le PC, prêts pour le plan Terraform dès l'activation du crédit étudiant.
- Résultat observé : 7 fichiers dans `infra/terraform-azure/`, workflow `cd-azure.yml` et guide `docs/AZURE_DEPLOIEMENT.md` présents, aucun commit, aucune ressource, aucune dépense.
- Lien : `infra/terraform-azure/` dans le dépôt local.

![Validation Terraform Azure](screenshots/07-03-terraform-azure-validate.png)

- Action : relire le code Azure et lancer `terraform fmt -check`, `terraform init -backend=false` et `terraform validate` sur une copie du code.
- Résultat attendu : configuration valide avant tout plan ou apply.
- Résultat observé : `Success! The configuration is valid.` Aucun apply, aucune ressource, aucune dépense.
- Lien : `infra/terraform-azure/main.tf` dans le dépôt local.

![Email de vérification Azure envoyé](screenshots/07-04-azure-email-verification-envoye.png)

- Action : refaire la vérification académique en fenêtre InPrivate, compte personnel connecté, pays Maroc, adresse scolaire organisationnelle du domaine universitaire, captcha validé.
- Résultat attendu : email de vérification envoyé à l'adresse scolaire organisationnelle.
- Résultat observé : message Azure confirmant l'envoi de l'email de vérification à l'adresse scolaire fournie.
- Lien : page Azure for Students, vérification académique, 20 décembre 2026.

![Crédit Azure for Students](screenshots/07-05-azure-students-credit.png)

- Action : ouvrir le portail Azure, page Education, après vérification académique.
- Résultat attendu : abonnement Azure for Students actif avec crédit étudiant, sans carte bancaire.
- Résultat observé : crédits disponibles 100 $US sur 100 $US, 365 jours avant expiration (expire le 20/12/2027), coûts de décembre 0,00 $US.
- Lien : portail Azure, Education, vue d'ensemble, 20 décembre 2026.

![Versions Terraform et Azure CLI](screenshots/07-06-terraform-azure-cli-versions.jpg)

- Action : installer Terraform et Azure CLI avec winget, corriger le PATH de session.
- Résultat attendu : outils disponibles dans le terminal VS Code.
- Résultat observé : Terraform v1.17.3 windows_amd64, Azure CLI 2.94.1.
- Lien : terminal VS Code, 20 décembre 2026.

![Connexion Azure CLI](screenshots/07-07-az-login-students.png)

- Action : `az login` avec le compte personnel, sélection de l'abonnement étudiant.
- Résultat attendu : abonnement Azure for Students sélectionné par défaut.
- Résultat observé : Tenant Répertoire par défaut, Subscription Azure for Students sélectionnée.
- Lien : terminal VS Code, 20 décembre 2026.
- État : aucune ressource Azure créée, aucun paiement, aucune carte saisie, aucun commit, aucun push. L'apply Terraform attendra le feu vert explicite d'Imane après confirmation du crédit.
- Lien : `infra/terraform-azure/README.md` et `docs/AZURE_DEPLOIEMENT.md` dans le dépôt local.

![Clé SSH et tfvars](screenshots/07-08-ssh-key-tfvars.jpg)

- Action : créer la clé SSH ED25519 locale et écrire `terraform.tfvars` (non commité).
- Résultat attendu : clé publique injectée dans la VM, SSH restreint à l'IP publique d'Imane en /32.
- Résultat observé : paire de clés créée, tfvars écrit.
- Lien : terminal VS Code, 20 décembre 2026.

![Régions Azure autorisées](screenshots/07-09-azure-regions-autorisees.jpg)

- Action : vérifier l'abonnement et la policy des régions autorisées après refus de France Centrale, Europe de l'Ouest et Europe du Nord pour les tailles B.
- Résultat attendu : liste des régions permises pour l'abonnement étudiant.
- Résultat observé : Azure for Students Enabled, régions autorisées spaincentral, northcentralus, austriaeast, denmarkeast, belgiumcentral. Région retenue : Spain Central, la plus proche.
- Lien : `az policy assignment list`, terminal VS Code, 20 décembre 2026.

![Tailles B en Spain Central](screenshots/07-10-spain-b-sizes.jpg)

- Action : lister les tailles B en spaincentral.
- Résultat attendu : Standard_B2ms sans restriction.
- Résultat observé : Standard_B2ms présente, restrictions vides.
- Lien : `az vm list-skus`, terminal VS Code, 20 décembre 2026.

![Terraform init Azure](screenshots/07-11-terraform-init-azure.png)

- Action : `terraform init` dans `infra/terraform-azure`.
- Résultat attendu : provider azurerm installé, lock file créé.
- Résultat observé : Terraform has been successfully initialized, azurerm v4.81.0.
- Lien : `infra/terraform-azure/versions.tf`.

![Terraform plan Azure](screenshots/07-12-terraform-plan-azure.jpg)

- Action : `terraform plan -out=tfplan` avec l'abonnement étudiant.
- Résultat attendu : plan sans destruction, ressources en Spain Central.
- Résultat observé : Plan: 13 to add, 0 to change, 0 to destroy. Groupe rg-maintenanceops-prod, stockage maintenanceopsartifacts, IP publique et VM connus après apply. Aucune ressource créée par le plan.
- Lien : `infra/terraform-azure/main.tf`, plan sauvegardé localement dans tfplan (non commité).

---

## Captures

Les captures sont prises au fur et à mesure des tâches réalisées et rangées dans `docs/evidence/devops/screenshots/`. Chaque capture ajoutée au rapport final doit être accompagnée de l'action, du résultat attendu, du résultat observé et du lien vers le code ou l'exécution.
# MaintenanceOps — Journal de preuves DevOps, section Azure (captures 07-13 à 07-26)

Texte prêt à coller dans `docs/evidence/devops/RAPPORT_PREUVES_DEVOPS.md`.
Les liens ci-dessous pointent vers `docs/evidence/devops/screenshots/`.
Avant le PDF final : masquer tout identifiant d'abonnement et toute adresse IP publique visibles sur les captures.

## Déploiement Azure avec Terraform — tentatives et blocages rencontrés

Le déploiement cloud est financé par le crédit Azure for Students (100 $, sans carte bancaire, 0 € à la charge de l'équipe). Plusieurs régions ont été essayées parce qu'Azure a refusé la création de la machine virtuelle pour des raisons de capacité, ou a renvoyé des erreurs temporaires de propagation des ressources. Ces échecs sont documentés honnêtement ci-dessous : ils montrent la démarche de diagnostic, pas un déploiement réussi. Au moment de la capture 07-26, aucune machine virtuelle n'existait encore, donc K3s et l'application n'étaient pas encore déployés dans le cloud.

| Capture | Action | Résultat attendu | Résultat observé |
|---|---|---|---|
| [07-13-terraform-apply-image-error.jpg](../screenshots/07-13-terraform-apply-image-error.jpg) | Premier `terraform apply` en Spain Central | Création des 13 ressources, dont la VM Ubuntu | Échec : l'image VM demandée n'était pas disponible dans cette région. Correction ensuite vers l'offre `ubuntu-24_04-lts`, SKU `server`, de l'éditeur Canonical. |
| [07-14-terraform-apply-capacity.jpg](../screenshots/07-14-terraform-apply-capacity.jpg) | Nouvel apply en Spain Central avec l'image corrigée, VM `Standard_B2ms` | Création de la VM K3s | Échec `SkuNotAvailable` : pas de capacité disponible pour cette taille de VM dans la région à ce moment-là. |
| [07-15-terraform-apply-b2s-capacity.jpg](../screenshots/07-15-terraform-apply-b2s-capacity.jpg) | Apply en Spain Central avec une VM plus petite, `Standard_B2s` | Création de la VM malgré la capacité limitée | Même échec de capacité pour `Standard_B2s`. |
| [07-16-terraform-destroy-spain.jpg](../screenshots/07-16-terraform-destroy-spain.jpg) | Destruction des ressources partielles créées en Spain Central | Nettoyage complet avant de changer de région, pour ne pas consommer le crédit étudiant | Ressources partielles détruites. |
| [07-17-terraform-apply-belgium-error.jpg](../screenshots/07-17-terraform-apply-belgium-error.jpg) | Apply en Belgium Central | Création des 13 ressources | Création partielle (groupe de ressources, IP publique, NSG), puis erreurs Azure `404 ResourceNotFound` à la relecture du réseau virtuel et du compte de stockage : incohérence temporaire de propagation côté Azure. |
| [07-18-terraform-apply-belgium-retry.jpg](../screenshots/07-18-terraform-apply-belgium-retry.jpg) | Nouvelle tentative en Belgium Central | Reprise et fin de la création | Le réseau virtuel a été recréé, mais la création du sous-réseau a de nouveau renvoyé une erreur `404`. Le groupe de ressources belge a ensuite été supprimé. |
| [07-19-terraform-plan-northcentralus.jpg](../screenshots/07-19-terraform-plan-northcentralus.jpg) | `terraform plan` en North Central US | Plan propre avant apply | Plan : 13 ressources à ajouter, 0 à modifier, 0 à détruire. |
| [07-20-terraform-apply-us-error.jpg](../screenshots/07-20-terraform-apply-us-error.jpg) | Apply en North Central US | Création des 13 ressources | Création partielle (groupe de ressources, IP publique, NSG, réseau virtuel), puis erreurs `404` à la relecture du sous-réseau et du stockage. |
| [07-21-terraform-apply-us-retry.jpg](../screenshots/07-21-terraform-apply-us-retry.jpg) | Reprises successives en North Central US, avec attente de propagation et apply en série (`-parallelism=1`) | Avancer ressource par ressource jusqu'à la VM | Progression réelle : compte de stockage, conteneurs, sous-réseau, interface réseau et association NSG créés au fil des reprises. |
| [07-22-terraform-apply-us-capacity.jpg](../screenshots/07-22-terraform-apply-us-capacity.jpg) | Création de la VM `Standard_B2ms` en North Central US | VM K3s créée | Échec de capacité pour `Standard_B2ms` dans cette région. |
| [07-23-terraform-apply-us-b2s-capacity.jpg](../screenshots/07-23-terraform-apply-us-b2s-capacity.jpg) | Création de la VM `Standard_B2s` en North Central US | VM K3s créée avec la taille réduite | Échec de capacité également pour `Standard_B2s`. Le groupe de ressources américain a ensuite été supprimé. |
| [07-24-terraform-plan-austria.jpg](../screenshots/07-24-terraform-plan-austria.jpg) | `terraform plan` en Austria East, VM `Standard_B2ms` | Plan propre avant apply | Plan : 13 ressources à ajouter, 0 à modifier, 0 à détruire. |
| [07-25-terraform-apply-austria-error.jpg](../screenshots/07-25-terraform-apply-austria-error.jpg) | Apply en série en Austria East | Création des 13 ressources | Groupe de ressources créé, puis erreurs `404` à la relecture du réseau virtuel et du compte de stockage, avant même l'étape de la VM. La capacité VM en Autriche n'a donc pas pu être testée. |
| [07-26-terraform-plan-paris.jpg](../screenshots/07-26-terraform-plan-paris.jpg) | Suppression du groupe de ressources autrichien, bascule de la région vers France Central (Paris), puis `terraform plan` | Plan propre avant apply à Paris | Plan : 13 ressources à ajouter, 0 à modifier, 0 à détruire. L'apply à Paris restait à lancer au moment de cette capture. |

## Ce que cette section prouve, et ce qu'elle ne prouve pas encore

Prouvé par ces captures : le code Terraform produit un plan cohérent de 13 ressources dans chaque région essayée, les erreurs rencontrées viennent de la capacité Azure et de la propagation des ressources, et chaque tentative ratée a été nettoyée avant de changer de région pour protéger le crédit étudiant.

Pas encore prouvé à ce stade : la création effective de la VM, l'installation de K3s, le déploiement de l'application et du monitoring, l'URL publique et les tests cloud. Ces preuves seront ajoutées dans la suite du journal une fois l'apply réussi, avec un second `terraform plan` sans changement.
# MaintenanceOps — Journal de preuves DevOps, suite Azure et déploiement (captures 07-27 à 09-03)

Texte prêt à coller dans `docs/evidence/devops/RAPPORT_PREUVES_DEVOPS.md`, après la section 07-13 à 07-26.
Les liens pointent vers `docs/evidence/devops/screenshots/`.
Avant le PDF final : masquer tout identifiant d'abonnement visible sur les captures.

## Déploiement réussi en Denmark East

Paris (France Central) a été refusé par la politique de l'abonnement étudiant. La région Denmark East, autorisée et non encore essayée, a permis de créer la machine virtuelle. Les incohérences de propagation Azure ont été résolues par l'import Terraform des ressources déjà créées, sans supprimer le groupe de ressources contenant la VM.

| Capture | Action | Résultat attendu | Résultat observé |
|---|---|---|---|
| [07-27-terraform-apply-paris-disallowed.jpg](../screenshots/07-27-terraform-apply-paris-disallowed.jpg) | `terraform apply` en France Central (Paris) | Création des 13 ressources à Paris | Refus Azure `403 RequestDisallowedByAzure` sur le réseau, le NSG, l'IP publique et le stockage : France Central n'est pas une région autorisée pour l'abonnement Azure for Students. Groupe de ressources parisien supprimé. |
| [07-28-terraform-plan-denmark.jpg](../screenshots/07-28-terraform-plan-denmark.jpg) | Bascule vers Denmark East puis `terraform plan` | Plan propre avant apply | Plan : 13 ressources à ajouter, 0 à modifier, 0 à détruire. |
| [07-29-terraform-import-subnet-denmark.jpg](../screenshots/07-29-terraform-import-subnet-denmark.jpg) | Apply en Denmark East, puis `terraform import` du sous-réseau existant | VM créée et état Terraform cohérent | VM `vm-maintenanceops-k3s`, réseau, IP publique, compte de stockage et conteneurs `dvc`, `mlflow`, `releases` créés. Le sous-réseau existait dans Azure hors état : import réussi (« Import successful »), puis import de l'association NSG et création du rôle d'accès au stockage. |
| [07-30-terraform-apply-denmark-complete.jpg](../screenshots/07-30-terraform-apply-denmark-complete.jpg) | Fin de l'apply et affichage des sorties Terraform | Infrastructure complète | Apply terminé, sorties affichées : IP publique, groupe de ressources, commande SSH, compte de stockage. |
| [07-31-terraform-plan-no-changes.jpg](../screenshots/07-31-terraform-plan-no-changes.jpg) | Second `terraform plan` après l'apply | Aucune différence entre le code et l'infrastructure réelle | « No changes. Your infrastructure matches the configuration. » |

## K3s et déploiement de l'application

Les images déployées sont celles publiées sur GHCR depuis le commit `2793f08` de `main`, référencées par digest immuable : API `sha256:30ce295e…`, frontend `sha256:6552826c…`. L'accès externe passe par l'Ingress Traefik de K3s, sur le nom `maintenanceops.9.205.153.140.nip.io`.

| Capture | Action | Résultat attendu | Résultat observé |
|---|---|---|---|
| [08-01-k3s-ready-denmark.jpg](../screenshots/08-01-k3s-ready-denmark.jpg) | Connexion SSH à la VM, `cloud-init status`, `kubectl get nodes` et `get pods -A` | Nœud K3s prêt, composants système en marche | cloud-init terminé, nœud `vm-maintenanceops-k3s` en état Ready (control-plane, Ubuntu 24.04), CoreDNS, Traefik, metrics-server et local-path-provisioner Running. |
| [08-02-k8s-deploy-created.jpg](../screenshots/08-02-k8s-deploy-created.jpg) | Application des manifestes `deploy/k8s/base/` et définition des images par digest | Namespace, PVC, Deployments et Services créés | Namespace, PVC `api-data`, Deployments api et frontend, Services créés, images mises à jour vers les digests GHCR, pods en création. |
| [08-03-rollout-success.jpg](../screenshots/08-03-rollout-success.jpg) | Ingress Traefik appliqué, attente des rollouts, `get pods,svc,ingress,pvc` | Application disponible publiquement | Rollouts api et frontend réussis, 3 pods Running (1 api, 2 frontend), Ingress sur `maintenanceops.9.205.153.140.nip.io`, PVC Bound en local-path. URL publique testée depuis une autre machine : frontend 200, `/api/health` ok, `/api/ready` modèle `C1-b08daf0ec92d`, prédiction valide 200, entrée invalide 422 avec détail des champs, prédiction valide à nouveau 200. |
| [08-04-pod-replaced.jpg](../screenshots/08-04-pod-replaced.jpg) | Suppression d'un pod frontend | Kubernetes recrée automatiquement le pod | Pod supprimé, rollout frontend à nouveau réussi, nouveau pod Running avec un nom différent, 2 réplicas disponibles. |
| [08-05-rollback.jpg](../screenshots/08-05-rollback.jpg) | Déploiement d'une nouvelle version (tag `latest`), puis `rollout undo` | Retour à la version précédente par digest | Nouvelle version déployée, rollback réussi (« rolled back », rollout terminé, 2/2 disponibles), URL publique toujours en 200 après le retour arrière. |

## Monitoring Prometheus, Grafana et Alertmanager

Le secret administrateur Grafana a été créé directement dans le cluster, hors Git. L'alerte vise les entrées rejetées : cinq prédictions invalides en une minute.

| Capture | Action | Résultat attendu | Résultat observé |
|---|---|---|---|
| [09-01-monitoring-created.jpg](../screenshots/09-01-monitoring-created.jpg) | Création du secret Grafana hors Git, application des manifestes `deploy/k8s/monitoring/` | Prometheus, Grafana et Alertmanager créés | Secret configuré, ConfigMaps, PVC, Deployments et Services créés, pods en création. |
| [09-02-monitoring-running.jpg](../screenshots/09-02-monitoring-running.jpg) | Attente des rollouts monitoring, `get pods,svc` | Stack de monitoring disponible | Rollouts Prometheus, Grafana et Alertmanager réussis, tous les pods du namespace Running, Services ClusterIP présents. |
| [09-03-alert-invalid.jpg](../screenshots/09-03-alert-invalid.jpg) | Envoi de 6 prédictions invalides sur l'URL publique, lecture des alertes Prometheus | Alerte déclenchée par les entrées rejetées | 6 réponses 422, alerte `invalid_predictions` présente dans Prometheus, compteur `invalid_predictions_total` à 7. |

## Ce que cette section prouve

Prouvé : infrastructure Terraform complète et stable (second plan sans changement), VM Azure financée par le crédit étudiant sans carte bancaire, K3s prêt, application déployée par digest GHCR et accessible publiquement, smoke test valide/invalide/valide réussi depuis une autre machine, remplacement automatique d'un pod, rollback vérifié, monitoring déployé avec alerte testée sur entrées rejetées.

Reste à documenter dans le rapport final : journal complet, README, schéma d'architecture, estimation de coût, preuves qualité (test en échec puis corrigé, Quality Gate refusée puis satisfaite, couverture publiée) et entraînement continu DVC/MLflow. Le déploiement Denmark East est conservé jusqu'à l'évaluation, puis détruit avec `terraform destroy` pour préserver le crédit étudiant.
