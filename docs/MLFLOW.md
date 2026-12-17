# MLflow : suivi des expériences et Model Registry (phase 11)

> Mesuré le 2026-12-17, MLflow 3.18.1, serveur local. Preuves : [evidence/phase11/](evidence/phase11/).

## Lancer le serveur local

```powershell
.\.venv\Scripts\mlflow.exe server --backend-store-uri sqlite:///var/mlflow/mlflow.db --artifacts-destination var/mlflow/artifacts --host 127.0.0.1 --port 5000 --workers 1
```

UI : http://localhost:5000. Les scripts lisent `MLFLOW_TRACKING_URI` (défaut `http://127.0.0.1:5000`). `var/` n'est pas versionné.

## Conventions (`ml/tracking.py`)

- Expérience `maintenanceops-training`, modèle enregistré `maintenanceops-failure-classifier`.
- Chaque run : paramètres, métriques de **validation** (avec IC bootstrap), ressources, tags de traçabilité (commit Git, hash DVC des données, md5 de `dvc.lock` et `params.yaml`, SHA-256 de l'artefact et du jeu de validation), artefacts (`artifact/` = `model.joblib` + `metadata.json` servis, évaluation, benchmark, rapports, config).
- Décision de promotion attachée au run, **acceptée ou refusée** (`promotion_status`). Seul un run accepté peut être enregistré.
- Alias `candidate` (accepté, en attente du smoke test) et `champion` (déplacé **uniquement** avec un rapport de smoke test réussi qui a vérifié ce label `vN` et ce SHA-256).
- Une version récupérée (`python -m ml.tracking fetch --alias champion --dst <dir>`) est vérifiée par SHA-256.

## État actuel

| Version | Run | Config / données | Artefact | Statut |
|---|---|---|---|---|
| v1 | `b6e5eb93fd2c40d592217c81eba7a86a` | C1 / D1 | `b08daf0e…486f0` (identique au modèle stable) | accepté (17/17 contrôles ; « 18 » dans une version antérieure, corrigé), smoke test 12/12 en staging local ; champion jusqu'au scénario A |
| v2 | `3264f902b7d746c7bd3721885bb47995` | C1 / D2 | `484eea01…fd3b19` | scénario A : accepté 20/20, smoke test 12/12 ; champion jusqu'au scénario B |
| v3 | `8ec6f3d671e349c2b462168283df7f02` | C2 / D2 | `4fcf2d3d…2ec499` | scénario B : accepté 20/20, smoke test 12/12, **champion** |

Runs refusés, conservés dans MLflow sans version de registry : `31bcf48e…` (A1), `9632cc99…` (B1), `dc52a839…` (D). Run `cf9fa771…` : cycle interrompu en phase 11 (encodage console), marqué `crashed`. Tableau complet : [mlflow_runs_table.txt](evidence/phase14/mlflow_runs_table.txt).

Un premier run (`cf9fa771…`) a planté après journalisation à cause de l'encodage de la console Windows, avant toute décision : il est conservé, marqué `FAILED` et `ct_status=crashed`.

Le modèle téléchargé depuis le registry donne exactement le même score que le modèle servi (0,05446742374536859 sur l'entrée du smoke test). Après la phase 14, l'application locale (port 8000) sert **`v3`** ; les bundles précédents sont sauvegardés dans `var/bundle-backups/`.

Cycle complet (détection, réentraînement, décision, release, confirmation) : `ml/ct.py`. La documentation détaillée du CT et du contrat CT → CD est prévue en phase 12.
