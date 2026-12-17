# Tests, intégration et preuves

> Document vivant. Résultats **réellement observés** en local (Windows 11, Python 3.12.10, Node 24.15), avec la date de la mesure. Toutes les preuves sont dans [evidence/](evidence/).

## 1. Commandes

| Partie | Commande (depuis la racine) | Ce qui est vérifié |
|---|---|---|
| Backend : lint | `python -m ruff check .` puis `python -m ruff format --check .` | style, imports, erreurs courantes |
| Backend : tests | `python -m pytest --cov` | unitaires (`tests/unit`) + intégration API (`tests/integration`) ; seuil CI : 90 % |
| Frontend : lint | `npm --prefix frontend run lint` puis `run format:check` | ESLint (TypeScript, hooks React) et Prettier |
| Frontend : types | `npm --prefix frontend run typecheck` | TypeScript strict (`noUncheckedIndexedAccess`) |
| Frontend : tests | `npm --prefix frontend run test:coverage` | Vitest + Testing Library + MSW + axe-core |
| Frontend : build | `npm --prefix frontend run build` | build de production dans `frontend/dist/` |
| Intégration | `python scripts/smoke_test.py --frontend-url http://localhost:4173 --check-metrics` | pile réelle : build + proxy `/api` + API + modèle + historique |

## 2. Ce que couvrent les tests

### Backend (`tests/`)

- **Unitaires** : données, splits, prétraitement, variables physiques, entraînement, évaluation, packaging, politique de promotion, benchmark, configuration et briques de l'API.
- **Intégration API** : un **vrai petit bundle** est construit à partir de données synthétiques (entraînement, évaluation, packaging), puis l'API est testée de bout en bout : prédictions valides et invalides (bornes, NaN, chaînes, champs en trop, contrainte process ≥ air), historique, filtres, pagination, export CSV, statistiques, Model Card, performances, sondes, métriques Prometheus, bundle corrompu → 503.
- **Smoke test** (`tests/integration/test_smoke_test.py`) : le script de smoke test contre un **vrai serveur uvicorn** (API saine, mauvaise version attendue, modèle absent, API injoignable).

### Frontend (`frontend/src/**/*.test.ts(x)`)

- **Client API** : URL relative `/api`, enveloppe d'erreur, `request_id`, réponses non JSON, délai, réseau coupé, 502/503/504 du proxy traités comme « API injoignable », statuts acceptés (503 de `/ready`).
- **Logique** : formatage (jamais de valeur inventée : `—`), validation du formulaire (bornes de l'API, nombre strict, contrainte process ≥ air), erreurs 422 replacées sur les champs, filtres d'historique dans l'URL (lecture défensive, aller-retour, jours UTC inclusifs).
- **Pages** : rendu des 6 pages avec données, états vides, chargement, erreurs (API coupée, modèle non prêt, erreur 500 avec `request_id`), navigation, tiroir mobile, thème.
- **Accessibilité** : audit **axe-core** des 6 pages chargées (0 violation), plus un test qui vérifie que l'audit détecte bien des violations. Le contraste n'est pas calculable dans jsdom : il a été vérifié visuellement en clair et en sombre.

Les tests frontend simulent l'API avec MSW **uniquement dans les tests** ; aucune donnée simulée n'est livrée dans l'application.

## 3. Résultats (phase 9, 2026-12-17)

| Vérification | Résultat | Preuve |
|---|---|---|
| Ruff check / format | 0 erreur, 75 fichiers formatés | [backend_lint.txt](evidence/phase9/backend_lint.txt) |
| Pytest | **279 tests réussis** (82 s) ; couverture **96 %** (`app` + `ml`, branches incluses) | [backend_pytest.txt](evidence/phase9/backend_pytest.txt) |
| ESLint / Prettier / TypeScript | 0 problème / conforme / 0 erreur | [frontend_lint.txt](evidence/phase9/frontend_lint.txt) |
| Vitest | **70 tests réussis** (6 fichiers) ; couverture **95,8 %** des instructions, 90,0 % des branches | [frontend_vitest.txt](evidence/phase9/frontend_vitest.txt) |
| Build de production | réussi ; pages chargées à la demande (Recharts seulement pour les pages à graphiques) | [frontend_build.txt](evidence/phase9/frontend_build.txt) |
| Smoke test à travers le build de production | **13/13** ; score 0,0545 pour l'exemple du contrat (identique aux phases 4 et 5) | [smoke_test_frontend_proxy.json](evidence/phase9/smoke_test_frontend_proxy.json) |

## 3 bis. Résultats finaux (phase 14, 2026-12-17)

| Vérification | Résultat | Preuve |
|---|---|---|
| Ruff check / format | 0 erreur | [final_backend_pytest.txt](evidence/phase14/final_backend_pytest.txt) |
| Pytest | **327 tests réussis** (336 s, machine chargée) ; couverture **93 %** (`app` + `ml`, branches incluses ; seuil de la politique : 90 %) | idem |
| ESLint / TypeScript | 0 problème / 0 erreur | [final_frontend_checks.txt](evidence/phase14/final_frontend_checks.txt) |
| Vitest | **71 tests réussis** ; couverture **95,8 %** des instructions, 90,1 % des branches | idem |
| Build de production | réussi | idem |
| Smoke test de l'application locale servant v3 | **12/12** via le proxy du frontend (`--skip-predict` : rien n'est écrit dans l'historique local) | [final_smoke_local_app_v3.json](evidence/phase14/final_smoke_local_app_v3.json) |

Nouveaux tests depuis la phase 9 : DVC (pipeline, ignore), MLflow (`tracking`), CT (cycle complet simulé, workflow `ct.yml`), métriques Prometheus (phase 13) et cohérence des règles d'alerte, protocole d'évaluation finale (gel avant lecture du test, une seule évaluation).

**Isolation** : la fixture de session `protect_real_artifacts` (`tests/conftest.py`) force pour toute la suite une base SQLite en mémoire, un MLflow SQLite temporaire et un `MODEL_DIR` inexistant. Elle calcule aussi l'empreinte de `bundle/`, `models/`, `reports/`, `data/`, `dvc.lock`, `params.yaml`, `promotion_policy.yaml`, `var/maintenanceops.db`, `var/mlflow/artifacts`, `var/releases`, `var/staging` et `var/dvc-remote`, avant et après la suite, et **échoue** si un seul fichier a changé (`tests/unit/test_isolation_guard.py`). Les tests écrivent uniquement dans des répertoires temporaires (`tmp_path`).

## 4. Intégration manuelle réalisée (phase 9)

Pile isolée : API sur le port 8010 avec une base SQLite temporaire, build de production servi par `vite preview` (port 4173) avec le proxy `/api`. La base de l'utilisatrice n'a pas été modifiée par ces essais.

| Cas | Résultat observé | Capture |
|---|---|---|
| 40 lignes **réelles de validation** (jamais le test) envoyées via `/api/predict` | stockées ; TP 7, FN 3, FP 2, TN 28 sur cet échantillon | [01-dashboard.jpg](evidence/screenshots/01-dashboard.jpg) |
| Prédiction via le formulaire, couple hors plage d'entraînement | classe « Failure risk », score 0,965, seuil 0,5, avertissement hors plage, contexte de bande de score | [02-prediction-result.jpg](evidence/screenshots/02-prediction-result.jpg) |
| Historique filtré (`?label=failure_risk`), rechargement de la page | filtres conservés par l'URL | [03-history-filtered.jpg](evidence/screenshots/03-history-filtered.jpg) |
| **Persistance** : arrêt puis redémarrage de l'API | les 41 prédictions sont toujours là | [09-system-health-model-not-ready.jpg](evidence/screenshots/09-system-health-model-not-ready.jpg) (« 41 predictions stored ») |
| **Modèle indisponible** (`MODEL_DIR` vide) | `/health` 200, `/ready` 503 ; bandeau « Model not ready », cause `BundleError` affichée ; l'historique reste consultable | [09-prediction-model-not-ready.jpg](evidence/screenshots/09-prediction-model-not-ready.jpg) |
| **API arrêtée** derrière le proxy | « API unreachable » partout, bouton Retry | [09-dashboard-api-down.jpg](evidence/screenshots/09-dashboard-api-down.jpg) |
| Performances et Model Card (données du bundle) | métriques, IC bootstrap, courbes, comparaison, traçabilité | [04](evidence/screenshots/04-performance.jpg), [05](evidence/screenshots/05-model-information.jpg), [06](evidence/screenshots/06-system-health.jpg) |
| Thème sombre, mobile (375 px) | graphiques lisibles ; historique en cartes sur mobile | [07](evidence/screenshots/07-performance-curves-dark.jpg), [08](evidence/screenshots/08-prediction-mobile-dark.jpg), [08b](evidence/screenshots/08-history-mobile-dark.jpg) |

Défauts trouvés et corrigés pendant cette phase : un 502 du proxy (API arrêtée) s'affichait « Request failed (502) » au lieu de « API unreachable » ; l'historique sur mobile cachait le score et la décision (défilement horizontal) ; des valeurs de la Model Card étaient tronquées ; l'étiquette du point de fonctionnement de la courbe PR était coupée.

## 5. En attente de l'infrastructure DevOps (Imane)

- Tests **E2E Playwright** dans un navigateur réel, en CI.
- Analyse **SonarQube Cloud** (rapports `coverage.xml` et `frontend/coverage/lcov.info` déjà produits).
- Smoke test **après déploiement** dans le cluster et rollback automatique (script prêt, §12 du handoff).
