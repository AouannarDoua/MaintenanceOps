# Sélection, évaluation et politique de promotion du modèle — phases 3 et 4

Sections 1 à 5 : comparaison des modèles (phase 3). Sections 6 à 11 : évaluation détaillée, benchmark et politique de promotion (phase 4).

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

Le score retourné par `predict_proba` n'est **pas une probabilité calibrée** : voir la section 9.

---

## 6. Évaluation détaillée (phase 4)

> Exécution réelle de `python -m ml.evaluate` et `python -m ml.evaluation_study`. Rapports : `reports/metrics/validation.json` et `reports/metrics/evaluation_study.json`. Figures : `reports/figures/fig10` à `fig14` et `eval_*.png`.
> Tout est mesuré sur le **jeu de validation** (1 500 lignes, 51 pannes) au seuil 0,5. **Le jeu de test n'est jamais chargé** (`test_set_used: false`). C2 et D2 ne sont **pas** évalués.

| Modèle | Accuracy | Précision panne | Recall panne | F1 panne | F1 macro | Balanced acc. | ROC-AUC | AP | Brier | TN / FP / FN / TP |
|---|---|---|---|---|---|---|---|---|---|---|
| Dummy `most_frequent` | 0,966 | 0,000 | 0,000 | 0,000 | 0,491 | 0,500 | 0,500 | 0,034 | 0,0340 | 1449 / 0 / 51 / 0 |
| Dummy `stratified` | 0,936 | 0,091 | 0,098 | 0,094 | 0,531 | 0,532 | 0,532 | 0,040 | 0,0640 | 1399 / 50 / 46 / 5 |
| LogisticRegression + physique | 0,829 | 0,137 | 0,765 | 0,233 | 0,568 | 0,798 | 0,882 | 0,341 | 0,1206 | 1204 / 245 / 12 / 39 |
| **RandomForest C1 + physique (artefact)** | 0,957 | 0,429 | **0,824** | 0,564 | 0,770 | 0,892 | 0,952 | 0,809 | 0,0370 | 1393 / 56 / **9** / 42 |
| XGBoost + physique | **0,987** | 0,804 | 0,804 | **0,804** | **0,899** | **0,899** | **0,960** | **0,844** | 0,0123 | 1439 / 10 / 10 / 41 |
| RF C1 + calibration sigmoïde (étude) | 0,987 | 0,878 | 0,706 | 0,783 | 0,888 | 0,851 | 0,955 | 0,810 | **0,0116** | 1444 / 5 / 15 / 36 |

**Les baselines Dummy** (demandées par le cahier des charges ; elles manquaient en phase 3) montrent pourquoi l'accuracy est trompeuse ici. Un modèle qui ne prédit **jamais** de panne atteint 96,6 % d'accuracy, avec un recall de 0. Son F1 macro de 0,49 et son AP de 0,034, égal à la prévalence, sont les vrais planchers de référence.

### 6.1 Incertitude due aux 51 pannes (bootstrap stratifié, 1 000 rééchantillonnages)

| Métrique (C1) | Valeur | Écart-type | IC 95 % |
|---|---|---|---|
| F1 macro | 0,770 | 0,021 | [0,728 ; 0,810] |
| Recall panne | 0,824 | 0,053 | [0,725 ; 0,922] |
| Précision panne | 0,429 | 0,037 | [0,360 ; 0,505] |
| Average Precision | 0,809 | 0,048 | [0,714 ; 0,897] |

Une panne représente **1/51 ≈ 0,0196** de recall. L'écart-type du recall (0,053) correspond à environ **2,7 pannes**.

### 6.2 RandomForest contre XGBoost : bootstrap apparié (RF − XGB, mêmes lignes)

| Métrique | Différence moyenne | IC 95 % | P(RF meilleur) |
|---|---|---|---|
| F1 macro | −0,128 | [−0,165 ; −0,090] | 0,00 |
| Recall panne | +0,020 | [−0,039 ; +0,078] | 0,62 |
| Average Precision | −0,035 | [−0,080 ; +0,001] | 0,03 |

**Lecture honnête** : au seuil 0,5, XGBoost est **significativement meilleur** en F1 macro et en précision, et probablement meilleur en AP. L'avantage de RF en recall (une panne détectée de plus) **n'est pas significatif**. Le choix de RF C1 pour le CT, validé en phase 3, repose sur la priorité du cahier des charges et sur un recall au moins équivalent. Ce n'est **pas** une supériorité démontrée. Si les fausses alarmes devenaient le critère principal, XGBoost serait le meilleur choix.

## 7. Seuil de décision

Le balayage des seuils (fig13) est **descriptif** : il est mesuré sur la validation, il ne sert donc pas à choisir le seuil.

| Seuil (RF C1) | 0,20 | 0,30 | 0,40 | **0,50** | 0,60 | 0,70 | 0,80 |
|---|---|---|---|---|---|---|---|
| FN (pannes manquées / 51) | 4 | 5 | 7 | **9** | 11 | 12 | 19 |
| FP (fausses alarmes / 1 449) | 227 | 152 | 100 | **56** | 18 | 4 | 3 |
| F1 macro | 0,601 | 0,656 | 0,707 | **0,770** | 0,862 | 0,912 | 0,868 |

Les scores de RF sont gonflés par `class_weight="balanced"`, donc son F1 est très sensible au seuil. XGBoost l'est beaucoup moins : de 0,3 à 0,7, il ne perd qu'une panne de plus.

**Seuil optimisé SANS la validation** : on fait des prédictions hors-pli (5 plis) sur **D1 uniquement** et on cherche le seuil qui maximise le F1 macro. Le résultat est **0,71** pour RF (F1 hors-pli : 0,903 au lieu de 0,799 à 0,5). Appliqué à la validation, il donne F1 macro 0,912 et recall 0,765, soit **12 FN et 4 FP** au lieu de 9 FN et 56 FP.

**Décision : on garde le seuil 0,5.**
1. En maintenance prédictive, une panne manquée coûte plus cher qu'une fausse alarme. Le seuil 0,71 échange 3 pannes manquées supplémentaires contre 52 fausses alarmes en moins, un arbitrage métier qui n'est pas le nôtre par défaut.
2. Un seuil réglé par candidat ajouterait un deuxième paramètre appris : C1 et C2 ne seraient plus comparés « toutes choses égales ».
3. Le seuil est **versionné** : il figure dans `models/metadata.json` (`decision_threshold`) et dans `promotion_policy.yaml` (`evaluation.decision_threshold`). La politique **rejette** un candidat dont le seuil diffère.

Si l'équipe préférait un jour un autre seuil, il faudrait le choisir par le même protocole hors-pli sur les données d'entraînement, créer une nouvelle `policy_version` et l'appliquer à tous les candidats.

## 8. Analyse des erreurs de C1 (validation, seuil 0,5)

On joint les indicateurs de mode de panne (TWF, HDF, etc.) **après coup**, par `udi`, pour l'analyse seulement. Ils ne sont jamais des variables d'entrée.

| Mode de panne | Pannes en validation | **Manquées (FN) par C1** | Manquées par XGBoost |
|---|---|---|---|
| OSF (surcharge) | 14 | 0 | 0 |
| PWF (puissance) | 12 | 1 | 0 |
| HDF (dissipation) | 12 | 0 | 0 |
| PWF + OSF | 3 | 0 | 0 |
| **TWF (usure outil)** | 8 | **6** | **8** |
| Aucun mode signalé | 2 | 2 | 2 |

- **Faux négatifs (9)** : 6 sont des pannes d'usure (TWF). Le générateur les tire **au hasard** quand l'usure est entre 200 et 240 min (15 % de pannes dans cette fenêtre sur D1), donc aucun modèle ne peut les prédire de façon fiable. XGBoost les manque toutes les 8. Les 2 pannes « sans mode » sont du bruit pur. Il reste **une seule** erreur « évitable » (PWF, score 0,44). Les mécanismes déterministes (HDF, OSF, PWF) sont presque parfaitement détectés. Le score le plus haut parmi les FN est de 0,45 : aucune panne n'est manquée avec un score proche de 0.
- **Faux positifs (56)** : 39 sur des produits L, 15 sur M et 2 sur H. Cela suit la fréquence et le risque plus élevés des produits L. La moitié (50 %) se trouvent **près d'une frontière de mécanisme** : moins de 0,5 K de la règle HDF, ou à 10 % des seuils de puissance ou de contrainte. Ce sont des machines réellement proches de la panne. Leur score médian est de 0,56, juste au-dessus du seuil.

## 9. Calibration

| Modèle | Score moyen prédit | Taux de panne observé | Brier | Brier d'une constante (0,034) |
|---|---|---|---|---|
| RF C1 + physique | 0,150 | 0,034 | 0,0370 | 0,0328 |
| XGBoost + physique | 0,041 | 0,034 | 0,0123 | 0,0328 |
| RF C1 + sigmoïde | 0,034 | 0,034 | 0,0116 | 0,0328 |

- Les scores de C1 **surestiment fortement le risque** : 0,15 de moyenne pour 3,4 % de pannes réelles (fig12). Le décile le plus haut prédit 0,61 pour 0,29 observé. Son Brier score (0,037) est même **moins bon que celui d'une constante** (0,033). C'est la conséquence attendue de `class_weight="balanced"`, qui donne un poids de 14,76 aux pannes contre 0,52 aux lignes normales (rapport 28,5).
- La calibration sigmoïde (`CalibratedClassifierCV` sur D1, en 5 plis) corrige le Brier (0,0116), mais **fait chuter le recall à 0,706** au seuil 0,5 : 15 FN au lieu de 9. Elle n'est **pas adoptée** : elle changerait l'arbitrage FN/FP et ajouterait de la complexité au pipeline.
- **Conséquence pour l'API** : le champ de la réponse est documenté comme un **score de risque**, pas comme une probabilité (« 0,15 » ne veut pas dire « 15 % de chances de panne »).

## 10. Limites

1. **Déséquilibre (1:28)** : avec 51 pannes en validation, chaque métrique de la classe panne a un intervalle large (± 0,1 pour le recall). Des différences de 1 ou 2 FN entre modèles ne prouvent rien. C'est pour cela que la politique tolère exactement une panne de différence.
2. **Données synthétiques** : AI4I 2020 est **généré par des règles** connues (HDF, PWF, OSF) plus du bruit aléatoire (TWF, RNF). Les excellents scores sur HDF, PWF et OSF reflètent la redécouverte de ces règles, aidée par les variables physiques. Ils ne garantissent **rien** sur de vraies machines : capteurs bruités, dérive, pannes multicausales.
3. **Pannes aléatoires** : TWF et les pannes « sans mode » fixent un plafond de recall réaliste d'environ 0,8 à 0,85, quel que soit le modèle.
4. **Pas de dimension temporelle** : chaque ligne est indépendante, il n'y a ni séries temporelles ni historique par machine. La « maintenance prédictive » est ici une classification instantanée.
5. **Un seul jeu de validation** sert à la fois au choix de modèle (phase 3) et à la politique de promotion. Une sur-adaptation légère est possible : le jeu de test, intact, la mesurera au rapport final.

## 11. Benchmark (local Windows) et politique de promotion

**Benchmark** : `python -m ml.benchmark`, rapport `reports/benchmark/benchmark_local_windows.json`, plus 3 répétitions dans `reports/benchmark/runs/`. Machine : i7-12850HX, 24 threads, 31,7 Gio de RAM, Windows 11, en processus, **sans HTTP, Docker ni Kubernetes**.

| Mesure | C1 |
|---|---|
| Entraînement | 0,23 s (médiane de 5, après échauffement) |
| Démarrage à froid (imports + chargement) | 1,6 à 1,7 s (médiane), 3,3 s au maximum |
| `joblib.load` | 12 ms |
| Mémoire au repos / pic pendant l'inférence | 164 / 169 Mio (RSS du processus) |
| Latence unitaire p50 / p95 / p99 | 6,1 / 7,2 / 7,9 ms (2 000 appels après 100 d'échauffement) |
| Débit | 161 prédictions/s en séquentiel ; environ 150 000 lignes/s par lot |
| CPU | 100 % d'un cœur pendant les prédictions |
| Taille | `model.joblib` 144 494 o ; `metadata.json` 1 411 o |

**Variabilité** : la toute première exécution était 3 à 4 fois plus lente sur **tous** les postes, entraînement compris (p95 de 33,6 ms, entraînement de 0,45 s). La cause n'est pas établie : un CPU hybride avec cœurs P/E et la gestion d'énergie de Windows sont des hypothèses. Les 4 exécutions suivantes concordent (p95 de 7,05 à 7,30 ms). Les budgets de la politique couvrent largement le pire cas.

### Politique de promotion v1 (gelée le 2026-12-17, avant les scénarios A et B)

Fichier : `promotion_policy.yaml`. Implémentation : `ml/promotion.py`, une fonction pure testée par 32 tests dans `tests/unit/test_promotion.py`. Un candidat est promu **seulement si tous les contrôles passent** (ET logique).

| Contrôle | Seuil | Justification |
|---|---|---|
| Évalué sur la validation, même jeu que le champion | hash identique | Comparer sur des jeux différents n'a pas de sens ; le test est exclu |
| Seuil de décision | = 0,5 | Section 7 : même protocole pour tous les candidats |
| Validation des données | tous les rapports `passed` | Pas de modèle entraîné sur des données invalides |
| Tests logiciels | `pytest` réussi et couverture ≥ 90 % | Exigence du cahier des charges |
| **Plancher F1 macro** | ≥ 0,70 | Borne basse de l'IC 95 % de C1 (0,728), arrondie à 0,05 près vers le bas. Écarte les baselines (LR 0,568, Dummy 0,531) |
| **Plancher recall panne** | ≥ 0,70 | Borne basse de l'IC 95 % de C1 (0,725) : au plus 15 pannes manquées sur 51 |
| **Plancher AP** | ≥ 0,70 | Borne basse de l'IC 95 % de C1 (0,714). LR obtient 0,341 |
| **Non-régression du recall** | ≥ champion − 0,02 | **Exactement une panne manquée de plus** sur 51 (1/51 = 0,0196). C'est la métrique prioritaire, d'où une tolérance plus stricte que son bruit (1 écart-type = 2,7 pannes) |
| **Non-régression du F1 macro** | ≥ champion − 0,01 | Environ ½ écart-type bootstrap de C1 (0,021). La comparaison étant appariée (mêmes lignes), le bruit réel est plus faible que l'écart-type marginal |
| **Non-régression de l'AP** | ≥ champion − 0,025 | Environ ½ écart-type bootstrap de C1 (0,048) |
| Taille de l'artefact | ≤ 25 Mo | C1 : 0,14 Mo. Garde l'image et le chargement légers |
| Entraînement | ≤ 300 s | C1 : 0,23 s. Budget du job CT |
| Démarrage à froid | ≤ 30 s | C1 : 3,3 s au maximum. Cohérent avec la `startupProbe` (30 s) |
| Latence p95 (en processus) | ≤ 100 ms | C1 : 7 à 34 ms. Laisse de la place pour HTTP dans un objectif d'environ 200 ms de bout en bout |
| Pic mémoire | ≤ 300 Mio | C1 : 169 Mio. Tient dans la limite de 512 Mi du pod avec la pile API |

Les budgets de ressources ont des marges **larges** : le runner CT n'est pas la machine de mesure. Ils servent de garde-fous et ne départagent pas deux bons modèles.

**Règles de gel** :
- les valeurs ne changent jamais pour faire passer un candidat ;
- un test unitaire (`test_policy_is_frozen_with_the_documented_values`) échoue si un seuil est modifié ;
- toute révision exige une nouvelle `policy_version` justifiée par écrit, jamais entre l'évaluation d'un candidat et sa décision.

Avec cette politique, C1 serait accepté comme **premier** modèle (pas de champion : planchers et contrôles seuls ; 17 contrôles sur 17). Ce contrôle a été exécuté, mais aucune décision n'est enregistrée dans le dépôt : la promotion réelle se fera dans le workflow CT (phase 9).
