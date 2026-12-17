# Sélection du modèle — phase 3

> Rédigé le 2026-12-17. Chiffres issus d'une exécution réelle de `python -m ml.compare_models`.
> Rapports complets : `reports/metrics/model_comparison.json` et `reports/metrics/model_comparison.md`.

## 1. Protocole

| Élément | Choix | Raison |
|---|---|---|
| Entraînement | D1 (4 900 lignes, 166 pannes) | Ensemble actif |
| Validation croisée | 5 plis stratifiés sur D1 (seed 42), moyenne ± écart-type | Estimation plus stable que les 51 pannes de la validation seule |
| Évaluation | Jeu de **validation figé** (1 500 lignes, 51 pannes) | Le même pour toutes les versions |
| Jeu de test | **Jamais chargé** (`test_set_used: false` dans le rapport) | Réservé au rapport final |
| Seuil de décision | 0,5 pour tous les modèles, sans ajustement | Ajuster le seuil sur la validation rendrait ses scores optimistes |
| Déséquilibre | `class_weight="balanced"` (LR, RF) ; `scale_pos_weight = négatifs / positifs` ≈ 28,5 (XGBoost) | Pas de rééchantillonnage, donc aucune donnée synthétique ajoutée |
| Variantes | Chaque modèle avec et sans les variables physiques (`temp_diff`, `power_w`, `strain`) | Hypothèse issue de l'EDA |

Hyperparamètres :
- **LR** : `alpha=1.0` (équivalent à `C=1.0`), `max_iter=2000`.
- **RF** : configuration **C1** (`n_estimators=100`, `max_depth=5`, `class_weight=balanced`, `random_state=42`).
- **XGBoost** : `n_estimators=200`, `max_depth=4`, `learning_rate=0.1`.

## 2. Résultats réels

| Modèle | F1 macro (val) | Recall panne (val) | Précision panne (val) | AP (val) | ROC-AUC (val) | FN / TP / FP (val) | F1 macro CV (D1) | Recall CV (D1) | AP CV (D1) |
|---|---|---|---|---|---|---|---|---|---|
| LogisticRegression | 0,538 | 0,706 | 0,111 | 0,318 | 0,839 | 15 / 36 / 289 | 0,567 ± 0,006 | 0,806 ± 0,079 | 0,424 ± 0,096 |
| LogisticRegression + physique | 0,568 | 0,765 | 0,137 | 0,341 | 0,882 | 12 / 39 / 245 | 0,589 ± 0,009 | 0,843 ± 0,059 | 0,463 ± 0,098 |
| RandomForest C1 | 0,662 | 0,784 | 0,244 | 0,443 | 0,923 | 11 / 40 / 124 | 0,699 ± 0,031 | 0,855 ± 0,052 | 0,544 ± 0,116 |
| **RandomForest C1 + physique** | 0,770 | **0,824** | 0,429 | 0,809 | 0,952 | **9** / 42 / 56 | 0,802 ± 0,034 | **0,873 ± 0,041** | 0,847 ± 0,046 |
| XGBoost | 0,803 | 0,745 | 0,535 | 0,693 | 0,936 | 13 / 38 / 33 | 0,817 ± 0,033 | 0,753 ± 0,060 | 0,713 ± 0,075 |
| XGBoost + physique | **0,899** | 0,804 | **0,804** | **0,844** | **0,960** | 10 / 41 / **10** | **0,896 ± 0,020** | 0,819 ± 0,048 | **0,870 ± 0,036** |

## 3. Analyse

1. **Les variables physiques aident tous les modèles**, sur la validation comme en validation croisée. L'effet est spectaculaire pour la RandomForest : l'AP passe de 0,443 à 0,809. Cela confirme l'EDA : HDF, PWF et OSF sont des seuils sur ces quantités dérivées, qu'un arbre de profondeur 5 ne reconstruit pas facilement à partir des variables brutes.
2. **La baseline linéaire est nettement insuffisante** (AP ≤ 0,34, plus de 240 fausses alarmes sur 1 500). Le risque est non linéaire : il se concentre aux extrêmes.
3. **XGBoost + physique est le meilleur compromis global** (F1 macro, précision, AP, ROC-AUC).
4. **RandomForest C1 + physique a le meilleur recall**, sur la validation (9 FN) comme en validation croisée (0,873). C'est le critère prioritaire en maintenance : une panne non détectée coûte plus cher qu'une fausse alarme. Sa contrepartie est la précision : 56 fausses alarmes sur 1 449 machines normales, soit 3,9 % d'alertes inutiles.
5. **Prudence statistique** : avec 51 pannes, une différence de 1 ou 2 faux négatifs (9 contre 10) est **dans le bruit**. Les écarts-types de la validation croisée (0,02 à 0,05) le confirment.

## 4. Décision

| Décision | Justification |
|---|---|
| **Modèle du Continuous Training : RandomForest C1 avec variables physiques** | Le cahier des charges demande de privilégier RandomForest si ses résultats sont satisfaisants. Ils le sont : meilleur recall (val et CV), AP 0,81, ROC-AUC 0,95, artefact de 144 Ko entraîné en 0,33 s. Les scénarios C1 → C2 portent sur ce modèle. |
| **Variables physiques activées** (`params.yaml` → `features.engineered: true`) | Gain constant et important, sans fuite : elles sont calculées **uniquement** à partir des 6 entrées, à l'intérieur du pipeline. L'API reçoit toujours les 6 variables brutes. |
| **XGBoost documenté comme alternative** | Il est meilleur en précision et en F1 macro. Il pourrait remplacer RF si les fausses alarmes devenaient le critère principal, mais il n'est pas utilisé dans le CT. |
| **Seuil 0,5 conservé** | Aucun réglage sur la validation. La calibration et l'analyse fine des faux négatifs relèvent de la phase 4. |

**Volontairement non fait** : C2 (`max_depth=8`) et D2 n'ont **pas** été évalués. Leurs résultats seront découverts pour la première fois dans les scénarios A et B, ce qui garantit que ces démonstrations ne sont pas préparées d'avance.

## 5. Modèle C1 entraîné (artefact réel)

| Élément | Valeur |
|---|---|
| Fichier | `models/model.joblib` : un **seul** `sklearn.Pipeline` (`features` → `preprocess` → `model`) |
| Entrées | 6 variables brutes ; le modèle voit 11 colonnes (5 numériques + 3 physiques + 3 one-hot) |
| Durée d'entraînement | 0,331 s (PC de développement, un seul thread) |
| Taille | 144 494 octets (joblib, compression 3) |
| SHA-256 | `b08daf0ec92d35c00bfd9e3062db4ab26f7527c4b268d9402d87375f823486f0` |
| Métadonnées | `models/metadata.json` (configuration, paramètres, dataset D1 et son hash, commit Git, versions des bibliothèques) |
| Reproductibilité | Deux exécutions de `python -m ml.train` dans des processus séparés produisent un **SHA-256 identique**. Les tests vérifient des prédictions identiques. |
| Exemple de la spécification (M, 300 K, 310 K, 1 500 rpm, 40 Nm, 100 min) | Score de risque 0,0545, classe 0 (normal) |

Le score retourné par `predict_proba` n'est **pas une probabilité calibrée**. Avec `class_weight="balanced"`, il est attendu qu'il surestime le risque. Sa calibration sera mesurée en phase 4 (Brier score et courbe de fiabilité). Le Brier score sur la validation vaut 0,037 pour RF + physique, contre 0,012 pour XGBoost + physique.
