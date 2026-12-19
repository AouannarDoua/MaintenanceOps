# Dossier de preuves

Fichiers produits par les exécutions réelles du 2026-12-17 (sorties de commandes, rapports JSON, captures). Aucun n'a été modifié à la main après génération, sauf mention contraire.

> **Identifiants de commits** : ceux cités ici datent d'avant la réécriture de l'historique du 2026-12-19 ; commits actuels dans [COMMIT_MAP.md](../COMMIT_MAP.md).

| Dossier | Phase | Contenu |
|---|---|---|
| [phase9/](phase9/) | 9, intégration locale | lint, tests backend et frontend, build, smoke test 13/13 via le proxy du frontend |
| [phase10/](phase10/) | 10, DVC | `dvc status`, push/pull, reproduction dans un clone neuf (artefact identique à l'octet) |
| [phase11/](phase11/) | 11, MLflow | premier cycle CT (v1), décision 17/17, smoke tests staging et application, registry |
| [phase13/](phase13/) | 13, monitoring | `/metrics` réel après une requête invalide, Model Card servie comparée à l'artefact (7/7) |
| [phase14/](phase14/) | 14, scénarios et évaluation finale | voir ci-dessous ; synthèse : [RAPPORT_FINAL.md](../RAPPORT_FINAL.md) |
| [screenshots/](screenshots/) | 6 à 14 | captures de l'application et de MLflow |

## Phase 14

| Fichier | Contenu |
|---|---|
| `A1_rejected_*`, `A2_accepted_*` | scénario A (D1 → D2) : résumés et décisions des deux cycles, fin du rapport pytest du cycle refusé |
| `A_smoke_staging_v2.json`, `A_registry_after.json` | smoke test 12/12 de v2 en staging, registry après `confirm` |
| `B1_rejected_*`, `B2_accepted_*`, `B_smoke_staging_v3.json`, `B_registry_after.json` | scénario B (C1 → C2), idem pour v3 |
| `C_ct_run_stdout.json` | scénario C : cycle `skipped`, documentation seule |
| `D_rejected_summary.json`, `D_rejected_decision.json`, `D_mlflow_run.txt`, `D_registry_after.json` | scénario D : candidat C3 refusé par 5 critères, aucune version enregistrée, champion inchangé |
| `mlflow_runs_table.txt` | les 7 runs MLflow (décision, version, métriques, contrôles échoués) |
| `final_smoke_local_app_v3.json` | smoke test 12/12 de l'application locale (5173 → 8000) servant v3 |
| `final_model_card_v3.json` | Model Card servie par l'API (v3) |
| `inference_latency_v1_v3.txt` | latence d'inférence v1 vs v3 dans les mêmes conditions |
| `final_backend_pytest.txt`, `final_frontend_checks.txt` | vérification finale complète (lint, types, tests, couverture, build) ; dans le premier, le chemin local du dépôt est masqué en `<repo>` (2 avertissements de dépréciation) |

Résultats de l'évaluation finale sur le jeu de test : [reports/final/](../../reports/final/) (`selection_freeze.json` commité avant `test_evaluation.json`).

## Captures

| Fichier | Sujet |
|---|---|
| 01 à 09 | application (tableau de bord, prédiction, historique, performances, Model Card, santé, thème sombre, mobile, modes dégradés) |
| 10 | registry MLflow, champion v1 (phase 11) |
| 11, 12 | Model Card v1 dans l'interface, identifiants Git / DVC / MLflow / registry (phase 13) |
| 13 | registry MLflow après les scénarios : v1, v2, v3, `champion` = v3 |
| 14 | runs MLflow des scénarios (acceptés avec modèle enregistré, refusés sans modèle) |
| 15 | Model Card v3 servie par l'application locale |
