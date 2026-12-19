# Model Card : champion v3 (MaintenanceOps)

> Instantané au 2026-12-17 du modèle servi. La Model Card **de référence est dynamique** : `GET /model-card` et la page « Model Information » sont construites à partir du bundle réellement chargé (vérification SHA-256 au démarrage). Ce document reprend la réponse réelle de l'API ([final_model_card_v3.json](evidence/phase14/final_model_card_v3.json)).

> **Identifiants de commits** : ceux cités ici datent d'avant la réécriture de l'historique du 2026-12-19 ; commits actuels dans [COMMIT_MAP.md](COMMIT_MAP.md).

## Identité

| Champ | Valeur |
|---|---|
| Version | **v3** (registry MLflow `maintenanceops-failure-classifier`, version 3, alias `champion`) |
| Configuration | C2 : `RandomForestClassifier`, 100 arbres, `max_depth` 8, `class_weight` balanced, `random_state` 42 |
| Variables | 6 entrées (`product_type` L/M/H, températures air et process, vitesse, couple, usure outil) + 3 dérivées physiques (`temp_diff`, `power_w`, `strain`) |
| Sortie | score de risque dans [0, 1] et label (`failure_risk` si score ≥ 0,5) ; **le score n'est pas une probabilité calibrée** |
| Données d'entraînement | D2 : 7 000 lignes, 237 pannes (3,4 %), SHA-256 `7d63e964…e005bb`, hash DVC `239950c6…0ae5` |
| Artefact | `model.joblib`, SHA-256 `4fcf2d3d935b6cacb519baae26747ad68cce8942eda8648245f699257e2ec499`, 354 851 octets |
| Commit Git du code d'entraînement | `c489feef21f9` (introduction de C2 ; le cycle accepté `bc6b0df` n'a modifié qu'un test, l'artefact est identique) |
| Run MLflow | `8ec6f3d671e349c2b462168283df7f02` |
| Environnement | Python 3.12.10, scikit-learn 1.10.0, numpy 2.5.5, pandas 3.1.2, joblib 1.6.0 |

## Performances

Seuil 0,5, fixé avant toute évaluation. Intervalles : bootstrap 95 % (1 000 rééchantillonnages).

| Métrique | Validation (sélection) | **Test indépendant (une seule fois, après gel)** |
|---|---|---|
| Lignes / pannes | 1 500 / 51 | 1 500 / 51 |
| F1 macro | 0,845 [0,799 ; 0,887] | **0,874** [0,838 ; 0,911] |
| Rappel panne | 0,784 [0,667 ; 0,882] | **0,961** [0,902 ; 1,000] |
| Précision panne | 0,635 [0,539 ; 0,736] | **0,628** [0,547 ; 0,721] |
| Average precision | 0,840 [0,752 ; 0,919] | **0,955** [0,903 ; 0,994] |
| ROC AUC | 0,952 | 0,991 |
| Brier | 0,0194 | 0,0190 |
| Matrice (TN / FP / FN / TP) | 1426 / 23 / 11 / 40 | 1420 / 29 / 2 / 49 |

Lecture : le test est meilleur que la validation sur le rappel (49/51 contre 40/51). Avec 51 pannes par jeu, une panne vaut 2 points de rappel et les intervalles se recouvrent : l'écart est compatible avec la variance d'échantillonnage. Il ne justifie **aucune** modification du modèle, du seuil ou de la politique (protocole : [SCENARIOS.md](SCENARIOS.md#évaluation-finale-sur-le-jeu-de-test)). La précision reste modeste : environ 1 alerte sur 3 est une fausse alerte.

## Utilisation prévue et hors périmètre

- **Prévu** : prototype académique ; classer des états machine par risque pour prioriser des inspections, une personne décide.
- **Hors périmètre** : toute décision de sécurité ou d'arrêt automatique ; machines réelles (jamais validé sur des capteurs réels).

## Limites

- Données **synthétiques** (AI4I 2020) : performance réelle inconnue.
- Score **non calibré** : ne pas l'interpréter comme une probabilité ; l'API et l'interface l'affichent comme « risk score ».
- Hors des plages d'entraînement, la prédiction est une extrapolation : l'API la signale (`out_of_range`) et la compte (`prediction_out_of_range_inputs_total`).
- Les 5 modes de panne (TWF, HDF, PWF, OSF, RNF) sont fusionnés en une seule cible ; les pannes aléatoires (RNF) sont imprévisibles par construction.

## Historique des versions

| Version | Config / données | Statut | Raison |
|---|---|---|---|
| v1 | C1 / D1 | remplacée | champion initial (phase 11) |
| v2 | C1 / D2 | remplacée | scénario A accepté |
| **v3** | **C2 / D2** | **champion** | scénario B accepté, smoke test staging 12/12 |
| (non enregistrée) | C3 / D2 | refusée | scénario D : 5 critères de la politique v1 non satisfaits |
