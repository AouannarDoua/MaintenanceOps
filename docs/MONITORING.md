# Monitoring : métriques Prometheus de l'API et requêtes PromQL

> Phase 13, 2026-12-17. Instrumentation : [`app/metrics.py`](../app/metrics.py). La pile Prometheus / Grafana / Alertmanager appartient à Imane : ce document **propose** les requêtes et les règles, il ne configure rien. Preuves : [evidence/phase13/](evidence/phase13/).

## 1. Métriques exposées sur `GET /metrics`

Les labels sont à cardinalité bornée (gabarit de route, jamais le chemin brut ; noms de champs connus ou `other`). Aucune entrée utilisateur n'est collectée.

| Métrique | Type | Labels | Sens |
|---|---|---|---|
| `http_requests_total` | Counter | `method`, `route`, `status` | requêtes (routes inconnues → `unmatched`) |
| `http_request_duration_seconds` | Histogram | `method`, `route` | latence HTTP |
| `predictions_total` | Counter | `label` (`normal`, `failure_risk`), `model_version` | prédictions servies |
| `prediction_risk_score` | Histogram | — | distribution des scores (non calibrés) |
| `model_inference_duration_seconds` | Histogram | — | temps passé dans le modèle seul |
| `invalid_predictions_total` | Counter | — | requêtes `/predict` rejetées (422) |
| `invalid_prediction_fields_total` | Counter | `field` (6 entrées ou `other`) | **nouveau** : champs en cause dans les rejets |
| `prediction_failures_total` | Counter | `reason` (`model_not_ready`, `internal_error`) | **nouveau** : `/predict` non servi (503 / 500) |
| `prediction_out_of_range_inputs_total` | Counter | `field` | entrées valides hors plage d'entraînement |
| `prediction_storage_failures_total` | Counter | — | prédiction rendue mais non historisée |
| `model_loaded` | Gauge | — | 1 si un bundle vérifié est chargé |
| `model_load_duration_seconds` | Gauge | — | vérification + chargement du bundle |
| `model_info` | Gauge (= 1) | `model_version`, `config`, `artifact_sha256`, `mlflow_run_id`, `git_commit` | identité du modèle servi (**étendue** en phase 13) |
| `app_info` | Gauge (= 1) | `version`, `git_sha` | **nouveau** : version de l'application (`APP_VERSION`, `APP_GIT_SHA`) |

Les séries bornées (`prediction_failures_total`, `invalid_prediction_fields_total`, `predictions_total` pour la version chargée) sont créées à 0 au démarrage : `rate()` et `increase()` fonctionnent dès le premier scrape.

Vérification réelle sur l'API locale (une requête invalide avec `process_temperature` et `tool_wear` hors bornes) : `invalid_predictions_total 1.0`, `invalid_prediction_fields_total{field="process_temperature"} 1.0` et `{field="tool_wear"} 1.0`, les autres champs à 0 ([live_metrics_check.txt](evidence/phase13/live_metrics_check.txt)).

## 2. Requêtes PromQL (panneaux Grafana proposés)

| Panneau | Requête |
|---|---|
| Débit de requêtes par route | `sum by (route) (rate(http_requests_total[5m]))` |
| Taux d'erreurs 5xx | `sum(rate(http_requests_total{status=~"5.."}[5m])) / clamp_min(sum(rate(http_requests_total[5m])), 1e-9)` |
| Latence p50 / p95 de `/predict` | `histogram_quantile(0.95, sum by (le) (rate(http_request_duration_seconds_bucket{route="/predict"}[5m])))` |
| Latence du modèle seul p95 | `histogram_quantile(0.95, sum by (le) (rate(model_inference_duration_seconds_bucket[5m])))` |
| Prédictions par classe | `sum by (label) (rate(predictions_total[5m]))` |
| Part de « failure_risk » | `sum(rate(predictions_total{label="failure_risk"}[1h])) / clamp_min(sum(rate(predictions_total[1h])), 1e-9)` |
| Distribution des scores | `sum by (le) (increase(prediction_risk_score_bucket[1h]))` (heatmap) |
| Rejets de validation (422) | `sum(increase(invalid_predictions_total[5m]))` et `sum by (field) (increase(invalid_prediction_fields_total[1h]))` |
| Échecs de prédiction | `sum by (reason) (increase(prediction_failures_total[5m]))` |
| Extrapolation par champ | `sum by (field) (rate(prediction_out_of_range_inputs_total[1h]))` |
| Modèle servi | `model_info` (table), `max(model_loaded)` (stat) |
| Version applicative | `app_info` |

Repères mesurés : 6,5 % des prédictions du jeu de validation sont « failure_risk » (98/1 500) ; latence p95 du modèle seul en local : 7,4 ms ; HTTP client local : ~30-40 ms.

## 3. Règles d'alerte proposées

Fichier : [monitoring/prometheus_rules.example.yml](monitoring/prometheus_rules.example.yml), 8 règles (modèle non chargé, échecs de prédiction, rafale d'entrées invalides, taux de 5xx, latence p95, échecs d'écriture de l'historique, part d'extrapolation, dérive de la part « failure_risk »). Un test (`tests/integration/test_monitoring_rules.py`) vérifie que **chaque métrique utilisée par une règle est réellement exposée**. La syntaxe n'a pas été validée avec `promtool` (non installé localement) : `promtool check rules` est à exécuter côté DevOps.

**Tester l'alerte sur les entrées invalides** (après branchement) : envoyer 5 requêtes invalides en moins d'une minute, par exemple `examples/` ou `curl -X POST <api>/predict -d '{"product_type":"X"}' -H "Content-Type: application/json"`, puis vérifier `MaintenanceOpsInvalidInputBurst` dans Alertmanager.

## 4. Model Card dynamique

La Model Card (`GET /model-card`, page « Model Information ») est construite à partir du bundle **réellement chargé**. Vérification sur l'API locale servant v1 ([model_card_vs_artifact.txt](evidence/phase13/model_card_vs_artifact.txt)) : SHA-256 recalculé du `model.joblib` = valeur affichée ; version, commit Git, hash DVC, run MLflow et version du registry = ceux du `metadata.json` chargé ; métriques = rapport d'évaluation du bundle. Captures : [11](evidence/screenshots/11-model-card-v1-identity.jpg), [12](evidence/screenshots/12-model-card-v1-traceability.jpg).
