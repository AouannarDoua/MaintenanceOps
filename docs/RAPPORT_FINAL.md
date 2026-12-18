# Rapport final : Application Web, ML et MLOps (partie de Doua Aouannar)

> Projet MaintenanceOps, maintenance prédictive sur le jeu synthétique AI4I 2020 (UCI). Bilan au 2026-12-17. Les chiffres ci-dessous proviennent d'exécutions réelles ; chaque ligne renvoie à sa preuve ([dossier de preuves](evidence/README.md)). La partie DevOps & Cloud (Imane) est décrite dans [DEVOPS_HANDOFF.md](DEVOPS_HANDOFF.md).

## 1. Périmètre et répartition

| Doua (ce rapport) | Imane (DevOps & Cloud) |
|---|---|
| Frontend React / TypeScript / Tailwind, API FastAPI, ML, évaluation, tests, DVC, MLflow et Model Registry, Continuous Training, politique de promotion, Model Card, instrumentation Prometheus | CI/CD GitHub Actions, E2E Playwright, SonarQube Cloud, Docker, Terraform / AWS, Kubernetes (K3s), déploiement, smoke tests et rollback en production, Prometheus / Grafana / Alertmanager |

## 2. Phases

| Phase | Contenu | Statut | Documentation |
|---|---|---|---|
| 0 | Analyse et architecture | ✅ | [PHASE_0_ARCHITECTURE.md](PHASE_0_ARCHITECTURE.md) |
| 1 | Git, environnement Python 3.12, structure | ✅ | [README](../README.md) |
| 2 | Données, EDA, validation, splits gelés | ✅ | [DATA_CARD.md](DATA_CARD.md) |
| 3-4 | Pipeline, comparaison de modèles, évaluation, benchmark, politique de promotion gelée | ✅ | [MODEL_SELECTION.md](MODEL_SELECTION.md) |
| 5 | API FastAPI (prédiction, historique, Model Card, performances, santé, métriques) | ✅ | [DEVOPS_HANDOFF.md](DEVOPS_HANDOFF.md) §2-4 |
| 6-8 | Application web : tableau de bord, prédiction, historique, performances, Model Card, santé | ✅ | [README](../README.md) |
| 9 | Intégration locale, smoke test, accessibilité | ✅ | [TESTING.md](TESTING.md) |
| 10 | DVC : données versionnées, pipeline reproductible | ✅ | [DVC.md](DVC.md) |
| 11 | MLflow, Model Registry, alias `candidate` / `champion` | ✅ | [MLFLOW.md](MLFLOW.md) |
| 12 | Continuous Training, `ct.yml`, contrat CT → CD | ✅ | [CONTINUOUS_TRAINING.md](CONTINUOUS_TRAINING.md) |
| 13 | Métriques Prometheus, PromQL, règles d'alerte proposées, Model Card dynamique | ✅ | [MONITORING.md](MONITORING.md) |
| 14 | Scénarios A à D, évaluation finale sur le jeu de test | ✅ | [SCENARIOS.md](SCENARIOS.md), [MODEL_CARD.md](MODEL_CARD.md) |

Aucune phase de ma partie n'est bloquée. Ce qui dépend de l'infrastructure d'Imane est listé au §9.

## 3. Fonctionnalités livrées

- **Application web** (React 19, Vite, Tailwind 4) : tableau de bord, formulaire de prédiction piloté par le schéma de l'API (score réel, seuil, avertissements hors plage), historique filtrable avec pagination et export CSV, performances (intervalles bootstrap, matrice de confusion, ROC / PR, seuils, calibration, comparaison aux baselines), Model Card dynamique, santé du système ; thèmes clair et sombre, mobile, accessibilité (axe-core : 0 violation).
- **API** (FastAPI) : bundle de modèle vérifié par SHA-256 au démarrage, `/predict`, historique SQLite, statistiques, `/model-card`, `/model/performance`, sondes `/health` et `/ready`, `/metrics` Prometheus, enveloppe d'erreur avec `request_id`.
- **ML** : Random Forest avec variables physiques (`temp_diff`, `power_w`, `strain`) ; score de risque **non calibré**, présenté comme tel.
- **MLOps** : DVC (4 étapes), MLflow (suivi, registry, alias), Continuous Training (détection des changements, tests, évaluation, benchmark, décision selon la politique v1, release, promotion après smoke test), évaluation finale protégée (gel puis évaluation unique).

## 4. Résultats ML et MLOps

**Champion : v3** (C2 = Random Forest, `max_depth` 8, données D2). Seuil 0,5 fixé avant toute évaluation.

| | Validation (sélection) | Test indépendant (une seule fois, après gel) |
|---|---|---|
| F1 macro | 0,845 | **0,874** [0,838 ; 0,911] |
| Rappel panne | 0,784 | **0,961** (49/51) |
| Précision panne | 0,635 | 0,628 |
| Average precision | 0,840 | 0,955 |
| FN / FP | 11 / 23 | 2 / 29 |

Le test est meilleur que la validation, mais les intervalles se recouvrent : avec environ 50 pannes par jeu, l'écart relève de la variance d'échantillonnage. Il n'a entraîné aucune modification. Le jeu de test n'a jamais servi à l'entraînement, aux hyperparamètres, au seuil, à la sélection ou à la promotion ([selection_freeze.json](../reports/final/selection_freeze.json) commité avant [test_evaluation.json](../reports/final/test_evaluation.json)).

**Reproductibilité** : v3 a été reconstruit à l'identique (même SHA-256 `4fcf2d3d…2ec499`) dans un clone propre, à partir du seul fichier public UCI ([DEVOPS_HANDOFF.md](DEVOPS_HANDOFF.md) §16.2).

## 5. Scénarios (exécutés réellement, politique v1 inchangée)

| Scénario | Résultat | Champion après |
|---|---|---|
| A : données D1 → D2 | 1er cycle refusé (un test figeait D1), 2e accepté → v2, smoke test staging 12/12 | v2 |
| B : configuration C1 → C2 | 1er cycle refusé (un test figeait C1), 2e accepté → v3, smoke test staging 12/12 | **v3** |
| C : documentation seule | `skipped`, aucun entraînement | v3 |
| D : configuration C3 dégradée | refusé par 5 critères de métriques, aucune version enregistrée, modèles servis inchangés | v3 |

Détails, identifiants Git / DVC / MLflow et preuves : [SCENARIOS.md](SCENARIOS.md).

## 6. Tests et qualité

| | Résultat |
|---|---|
| Backend | ruff OK ; **327 tests réussis** ; couverture **93 %** ([preuve](evidence/phase14/final_backend_pytest.txt)) |
| Backend sans données (simulation du CI d'Imane) | 321 réussis, 6 ignorés (données absentes), couverture 92,87 % |
| Frontend | eslint et tsc OK ; **71 tests réussis** ; couverture 95,8 % des instructions ([preuve](evidence/phase14/final_frontend_checks.txt)) |
| Smoke test de l'application locale (v3) | 12/12 ([preuve](evidence/phase14/final_smoke_local_app_v3.json)) |
| Isolation | les tests n'écrivent que dans des répertoires temporaires ; une garde vérifie que les artefacts réels, le champion et la base locale ne changent pas ([TESTING.md](TESTING.md)) |

## 7. Captures d'écran

[Dossier des captures](evidence/screenshots/) : application (01 à 09), registry MLflow avec champion v1 (10), Model Card v1 avec identifiants (11, 12), registry après les scénarios avec champion v3 (13), runs MLflow des scénarios (14), Model Card v3 (15).

## 8. Limites

- Données **synthétiques** : performance réelle inconnue ; score non calibré (environ 1 alerte sur 3 est une fausse alerte).
- v3 a été accepté avec une marge de 0,0004 sur la non-régression du rappel (validation) : une panne manquée de plus que v2, deux fois moins de fausses alertes. C'est conforme à la politique v1 ; l'arbitrage rappel / précision pourra être revu dans une politique v2, jamais rétroactivement.
- Deux cycles CT ont été refusés par des tests trop stricts (corrigés pour vérifier des invariants) : la porte « tests » a fonctionné comme prévu.
- Mesures de performance prises sur un poste Windows chargé, pas dans un conteneur : à refaire dans le cluster.
- Historique des prédictions en SQLite (un seul pod) ; règles d'alerte non validées avec `promtool` ; MLflow et le remote DVC sont encore locaux.

## 9. En attente d'intégration DevOps (Imane)

Liste détaillée : [DEVOPS_HANDOFF.md](DEVOPS_HANDOFF.md) §15 ; récupération des artefacts : §16. Ce qui reste à faire :
- garde du CI à adapter aux pointeurs DVC (correctif testé, §10) et vérification du frontend à ajouter au CI ;
- images Docker ;
- remote DVC S3 et serveur MLflow partagé (reprise de l'historique local vérifiée) ;
- activation de `ct.yml`, puis workflow CD avec rollback ;
- Kubernetes ;
- Prometheus, Alertmanager et Grafana ;
- tests E2E Playwright et SonarQube Cloud.

**Rien n'a été déployé dans le cloud, aucune ressource payante n'a été créée.**
