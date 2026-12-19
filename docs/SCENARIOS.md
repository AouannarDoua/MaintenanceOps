# Scénarios de démonstration MLOps (phase 14)

> Exécutés **réellement** en local le 2026-12-17 sur la branche `feature/mlops`, avec le pipeline CT (`python -m ml.ct run`), le serveur MLflow local et l'API de staging locale (port 8020). Politique de promotion **v1 gelée, inchangée** pendant tous les scénarios (SHA-256 de `promotion_policy.yaml` : `3e56bec9…48291b08`, identique avant et après). Les splits gelés (`validation`, `test`) n'ont pas changé (sommes SHA-256 vérifiées). Le jeu de test n'a été lu par aucun scénario. Preuves brutes : [evidence/phase14/](evidence/phase14/).

> **Identifiants de commits** : ceux cités ici datent d'avant la réécriture de l'historique du 2026-12-19 ; commits actuels dans [COMMIT_MAP.md](COMMIT_MAP.md).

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

## Scénario C : modification de documentation, aucun réentraînement

Changement : commit `6508e2b`, ajout de ce fichier (`docs/SCENARIOS.md`), aucune donnée, configuration ni code ML.

```text
python -m ml.ct run --base 358af60   →   status: skipped
reason: no data, configuration or ML code change   (durée du cycle : 0,2 s)
```

Aucun entraînement, aucun run MLflow, aucune version : `champion = v3` inchangé ([C_ct_run_stdout.json](evidence/phase14/C_ct_run_stdout.json)). Dans le workflow `ct.yml`, ce cas ne déclenche même pas le job grâce aux filtres de chemins ; le CT le vérifie aussi lui-même (déclenchement manuel).

## Scénario D : candidat refusé, modèle stable conservé

Changement volontairement dégradé, décidé avant l'exécution et non ajusté : configuration **C3** (souches de décision, `max_depth: 1`), sur la branche locale `scenario/d-rejected` (commit `c35839b`), **jamais fusionnée**. Les tests de configuration y acceptent C3, pour que le refus vienne des métriques et non de la porte « tests ».

| Contrôle (politique v1) | Observé | Exigé | Résultat |
|---|---|---|---|
| Tests | passés, couverture 94,6 % | passés, ≥ 90 % | ✅ |
| F1 macro minimal | 0,5662 | ≥ 0,70 | ❌ |
| AP minimale | 0,3414 | ≥ 0,70 | ❌ |
| Rappel minimal | 0,7059 | ≥ 0,70 | ✅ |
| Non-régression F1 | 0,5662 | ≥ 0,8450 − 0,01 | ❌ |
| Non-régression rappel | 0,7059 | ≥ 0,7843 − 0,02 | ❌ |
| Non-régression AP | 0,3414 | ≥ 0,8397 − 0,025 | ❌ |

Décision : **refusé**, 15/20 contrôles (FN 15, FP 233 sur la validation). Vérifications après le cycle ([D_rejected_decision.json](evidence/phase14/D_rejected_decision.json), [D_mlflow_run.txt](evidence/phase14/D_mlflow_run.txt), [D_registry_after.json](evidence/phase14/D_registry_after.json)) :

- run MLflow `dc52a8397a1a476bb88af1655565665f` enregistré avec `promotion_status=rejected` et la liste des contrôles échoués ;
- **aucune** version de registry pour ce run (versions 1, 2, 3 seulement) ; alias `champion = 3`, `candidate` vide ;
- aucun bundle dans `var/releases/` ; SHA-256 des modèles servis (`bundle/` et staging) identiques avant et après.

## Bilan et traçabilité

| Scénario | Déclencheur | Cycles CT | Résultat final | Champion après |
|---|---|---|---|---|
| A (D1 → D2) | data | A1 refusé (test trop strict), A2 accepté | v2 enregistrée, staging 12/12 | v2 |
| B (C1 → C2) | config | B1 refusé (test trop strict), B2 accepté | v3 enregistrée, staging 12/12 | **v3** |
| C (docs) | aucun | 1 | `skipped`, rien n'est entraîné | v3 |
| D (C3 dégradé) | config | 1 | refusé par 5 critères de métriques | v3 |

Chaque version servie est reliée de bout en bout : commit Git → hash DVC des données → run MLflow (paramètres, métriques, artefacts, décision) → version du registry → bundle `vN` (manifeste SHA-256) → `model_info` dans `/metrics` et Model Card de l'API.

**Constat honnête** : deux cycles ont été refusés parce que des tests figeaient la version des données (D1) ou de la configuration (C1). Ce n'était pas une faiblesse du modèle, mais la porte « tests » a fonctionné comme prévu : aucun candidat n'est promu si un test échoue. Les tests ont été corrigés pour vérifier les invariants réels ; les seuils de promotion n'ont jamais été modifiés.

## Évaluation finale sur le jeu de test

Protocole (`ml/final_report.py`) : (1) gel écrit et commité de la sélection **avant** toute lecture du test (`reports/final/selection_freeze.json`, commit `7aa99cc` : v3, SHA-256, seuil 0,5) ; (2) une **seule** évaluation de cet artefact exact (commit `b668a4f`) ; une seconde exécution est refusée par le code ; (3) le résultat est rapporté, jamais réutilisé pour une décision. Le split de test n'était lu auparavant que par l'étape `validate` (schéma, disjonction des splits).

| Métrique (seuil 0,5) | Validation v3 | Test v3 [IC 95 %] |
|---|---|---|
| F1 macro | 0,845 | **0,874** [0,838 ; 0,911] |
| Rappel panne | 0,784 | **0,961** [0,902 ; 1,000] |
| Précision panne | 0,635 | **0,628** [0,547 ; 0,721] |
| Average precision | 0,840 | **0,955** [0,903 ; 0,994] |
| ROC AUC | 0,952 | 0,991 |
| Brier | 0,0194 | 0,0190 |
| TN / FP / FN / TP | 1426 / 23 / 11 / 40 | 1420 / 29 / 2 / 49 |

Le test est meilleur que la validation, surtout sur le rappel (49/51 contre 40/51). Avec 51 pannes par jeu, une panne vaut environ 2 points de rappel et les intervalles se recouvrent : l'écart est attribuable à la variance d'échantillonnage. Ce n'est pas une preuve que le modèle généralise mieux qu'estimé. Figures : [reports/final/figures/](../reports/final/figures/).
