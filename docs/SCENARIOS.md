# Scénarios de démonstration MLOps (phase 14)

> Exécutés **réellement** en local le 2026-12-17 sur la branche `feature/mlops`, avec le pipeline CT (`python -m ml.ct run`), le serveur MLflow local et l'API de staging locale (port 8020). Politique de promotion **v1 gelée, inchangée** pendant tous les scénarios (SHA-256 de `promotion_policy.yaml` : `3e56bec9…48291b08`, identique avant et après). Les splits gelés (`validation`, `test`) n'ont pas changé (sommes SHA-256 vérifiées). Le jeu de test n'a été lu par aucun scénario. Preuves brutes : [evidence/phase14/](evidence/phase14/).

## Protocole commun

1. Le changement est **commité** (le CT refuse un arbre de travail modifié, sauf sorties du pipeline).
2. `python -m ml.ct run --base <commit précédent>` : détection des changements (données, configuration, code ML) → `dvc repro` → tests + couverture → évaluation sur la validation fixe → benchmark → décision selon la politique v1 → enregistrement MLflow (run accepté **ou** refusé) → si accepté : version du registry, alias `candidate`, bundle publié dans `var/releases/vN`.
3. Si accepté : `ml.ct deploy-local` vers l'environnement de staging local, redémarrage de l'API de staging, `scripts/smoke_test.py --expect-model-version vN --expect-sha256 <sha>`, puis `ml.ct confirm` qui déplace l'alias `champion` seulement si ce smoke test a réussi pour cette version précise.

## Scénario A : D1 → D2, configuration C1 inchangée

Changement : `data/train/train.csv.dvc` et `manifest.json` (D2 = D1 + réserve, 7 000 lignes, 237 pannes ; hash DVC `239950c6…0ae5`). Déclencheur détecté : `data`.

| Cycle | Commits | Résultat | Run MLflow |
|---|---|---|---|
| A1 | `4e508d6` → `a87adf2` | **refusé** : 19/20 contrôles, échec `tests_passed` | `31bcf48e81ed44e9ac0d3cc959461dff` |
| A2 | `4e508d6` → `72a3d49` | **accepté** : 20/20 contrôles → registry **v2** | `3264f902b7d746c7bd3721885bb47995` |

Le cycle A1 a été refusé parce que le test `test_active_training_set_is_d1` fixait la version D1 : la porte « tests » a correctement bloqué la promotion, le champion v1 est resté en place, le candidat n'a été ni enregistré ni packagé. Correctif (commit `72a3d49`) : le test vérifie désormais l'invariant réel, indépendant de la version (le jeu d'entraînement est exactement l'union des pools gelés de sa version, identifiants uniques, hash du manifeste, aucun recouvrement avec validation et test). Les critères de promotion n'ont pas été touchés. Le même artefact a été reproduit à l'identique par A1 et A2 (SHA-256 `484eea01…fd3b19`).

Validation (1 500 lignes, 51 pannes, seuil 0,5) :

| Modèle | F1 macro | Rappel panne | AP | Brier | FN | FP |
|---|---|---|---|---|---|---|
| v1 (C1/D1, champion avant) | 0,7705 | 0,8235 | 0,8087 | 0,0370 | 9 | 56 |
| v2 (C1/D2, candidat) | 0,7717 | 0,8039 | 0,8272 | 0,0354 | 10 | 53 |

Non-régression : F1 0,7717 ≥ 0,7705 − 0,01 ; rappel 0,8039 ≥ 0,8235 − 0,02 ; AP 0,8272 ≥ 0,8087 − 0,025. Couverture des tests 94,6 %.
Déploiement : staging v2, smoke test **12/12** ([A_smoke_staging_v2.json](evidence/phase14/A_smoke_staging_v2.json)) → `champion = v2`.

## Scénario B : C1 → C2, données D2 inchangées

Changement : `params.yaml`, `config_name: C2`, `max_depth: 5 → 8` (changement prévu dans `params.yaml` depuis la phase 2). Déclencheur détecté : `config`.

| Cycle | Commits | Résultat | Run MLflow |
|---|---|---|---|
| B1 | `d44611b` → `c489fee` | **refusé** : 19/20, échec `tests_passed` | `9632cc99b27f445eac8629d635228649` |
| B2 | `d44611b` → `bc6b0df` | **accepté** : 20/20 → registry **v3** | `8ec6f3d671e349c2b462168283df7f02` |

B1 : `test_train_writes_artifact_and_metadata` fixait `config == "C1"` ; correctif `bc6b0df` (comparaison avec les paramètres réellement utilisés). Politique inchangée.

| Modèle | F1 macro | Rappel panne | AP | Brier | FN | FP |
|---|---|---|---|---|---|---|
| v2 (C1/D2, champion avant) | 0,7717 | 0,8039 | 0,8272 | 0,0354 | 10 | 53 |
| v3 (C2/D2, candidat) | 0,8450 | 0,7843 | 0,8397 | 0,0194 | 11 | 23 |

Non-régression : F1 0,8450 ≥ 0,7717 − 0,01 ; rappel 0,7843 ≥ 0,8039 − 0,02 = 0,7839 (**marge de 0,0004**) ; AP 0,8397 ≥ 0,8272 − 0,025. Le modèle plus profond divise les fausses alertes par plus de deux (53 → 23) au prix d'une panne manquée de plus (10 → 11) : la tolérance de rappel de la politique v1 l'autorise de justesse. Smoke test staging v3 **12/12** ([B_smoke_staging_v3.json](evidence/phase14/B_smoke_staging_v3.json)) → `champion = v3`.
