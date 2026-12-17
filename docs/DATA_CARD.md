# Data Card — AI4I 2020 Predictive Maintenance Dataset

> Phase 2 · rédigée le 2026-12-17 · tous les chiffres proviennent d'exécutions réelles
> (`ml.download_data`, `ml.validate_data`, `ml.split_data`, `notebooks/01_eda.ipynb`).

## 1. Source, licence et nature des données

| Élément | Valeur |
|---|---|
| Nom | AI4I 2020 Predictive Maintenance Dataset |
| Source officielle | [UCI Machine Learning Repository, dataset 601](https://archive.ics.uci.edu/dataset/601/ai4i+2020+predictive+maintenance+dataset) |
| URL de téléchargement | `https://archive.ics.uci.edu/static/public/601/ai4i+2020+predictive+maintenance+dataset.zip` |
| DOI | [10.24432/C5HS5C](https://doi.org/10.24432/C5HS5C) |
| Licence | **CC BY 4.0** : réutilisation autorisée avec attribution |
| Article de référence | S. Matzka (2020), *Explainable Artificial Intelligence for Predictive Maintenance Applications* |
| Nature | **Synthétique** : données générées pour reproduire des comportements réalistes, pas des mesures de machines réelles |
| Fichier | `ai4i2020.csv`, 522 048 octets |
| SHA-256 (CSV) | `dc6630cd9b1f0f853922fad78a1b6436570d3f1ec863f1dd5c4340ac56bc8a8e` (épinglé dans `ml/download_data.py`) |
| Téléchargé le | 2026-12-16 (UTC), provenance dans `reports/validation/raw_data_source.json` |

**Citation** : *AI4I 2020 Predictive Maintenance Dataset* [Dataset]. (2020). UCI Machine Learning Repository. https://doi.org/10.24432/C5HS5C

**Limite d'usage** : les données sont synthétiques. Un modèle entraîné dessus est un **prototype académique**, pas un système de maintenance industriel validé.

## 2. Schéma

| Colonne brute | Nom projet | Rôle | Type | Plage observée |
|---|---|---|---|---|
| UDI | `udi` | Identifiant de ligne (**pas une feature**) | int | 1 – 10 000 |
| Product ID | — | Identifiant, **supprimé** (sa 1re lettre répète `Type`) | str | — |
| Type | `product_type` | Feature catégorielle | L / M / H | 60,0 % / 29,97 % / 10,03 % |
| Air temperature [K] | `air_temperature` | Feature | float | 295,3 – 304,5 |
| Process temperature [K] | `process_temperature` | Feature | float | 305,7 – 313,8 |
| Rotational speed [rpm] | `rotational_speed` | Feature | float* | 1 168 – 2 886 |
| Torque [Nm] | `torque` | Feature | float | 3,8 – 76,6 |
| Tool wear [min] | `tool_wear` | Feature | float* | 0 – 253 |
| Machine failure | `machine_failure` | **Cible** | 0 / 1 | 339 pannes |
| TWF, HDF, PWF, OSF, RNF | — | **Supprimées** (fuite de la cible) | 0 / 1 | — |

\* Entiers dans le fichier brut, convertis en `float64` pour que modèle, signature MLflow et API acceptent les mêmes types.

## 3. Qualité (validation automatique `ml.validate_data`)

| Contrôle | Résultat |
|---|---|
| Colonnes attendues (14) | OK |
| Valeurs manquantes | 0 |
| Valeurs infinies | 0 |
| Doublons (lignes complètes / UDI / Product ID) | 0 / 0 / 0 |
| Lignes ayant exactement les mêmes 6 features | 0 |
| Catégories `Type` hors {L, M, H} | 0 |
| Valeurs hors bornes de plausibilité physique | 0 |
| `process_temperature < air_temperature` | 0 (écart observé : 7,6 à 12,1 K) |
| Cible binaire, deux classes présentes | OK |
| Incohérences cible ↔ types de panne (avertissement) | 9 pannes sans type ; 18 `RNF=1` sans panne ; 24 lignes multi-types |

Les incohérences cible ↔ types sont une **propriété connue** du dataset. Elles sont documentées et **pas corrigées** : modifier la cible reviendrait à inventer une vérité terrain.

### Bornes de plausibilité (`ml/features.py`, partagées avec l'API)

| Feature | Borne basse | Borne haute |
|---|---|---|
| `air_temperature` (K) | 250 | 350 |
| `process_temperature` (K) | 250 | 400 |
| `rotational_speed` (rpm) | 1 | 5 000 |
| `torque` (Nm) | 0 | 150 |
| `tool_wear` (min) | 0 | 500 |

Règle supplémentaire : `process_temperature ≥ air_temperature`.

Ces bornes rejettent les valeurs **physiquement impossibles**. Ce ne sont **pas** des limites de fonctionnement, et elles ne garantissent pas la fiabilité du modèle loin des plages observées.

## 4. Déséquilibre et fuite de la cible

- **339 pannes sur 10 000** (3,39 %), soit un ratio d'environ 1:28,5. Un modèle qui prédirait toujours « normal » atteindrait 96,6 % d'accuracy.
- Les métriques retenues sont donc le F1 macro, le recall de la classe panne, l'Average Precision et la balanced accuracy.
- **Fuite de la cible** : la règle « panne = au moins un indicateur parmi TWF, HDF, PWF, OSF, RNF » obtient une accuracy de 0,9973, un recall de 0,973 et une precision de 0,948. Ces indicateurs sont enregistrés avec la panne, donc ils sont exclus.
- `UDI` n'apporte aucun signal (r = −0,023 avec la cible). C'est un index ; il est conservé uniquement comme identifiant de ligne.

## 5. Partitions figées (`ml.split_data`, seed 42, stratification sur `machine_failure`)

| Partition | Lignes | Pannes | Taux | Usage | SHA-256 |
|---|---|---|---|---|---|
| `train_pool_d1` | 4 900 | 166 | 3,388 % | **D1**, l'ensemble d'entraînement actif | `d91288f0…f8da26` |
| `train_pool_reserve` | 2 100 | 71 | 3,381 % | Ajoutée à D1 pour former **D2** (scénario A) | `858f4f1b…474d96` |
| `validation` | 1 500 | 51 | 3,400 % | Comparaison et promotion, identique pour toutes les versions | `4c5ce5ee…a34c7a` |
| `test` | 1 500 | 51 | 3,400 % | **Rapport final uniquement**, jamais d'entraînement, de sélection ni de promotion | `2fb02340…542438` |

- Aucun chevauchement : les 6 paires de partitions ne partagent aucun `udi`, et leur union couvre exactement les lignes 1 à 10 000.
- Reproductible : refaire le split depuis le fichier brut avec `params.yaml` redonne exactement les mêmes partitions (test `test_real_split_is_reproducible_from_raw`).
- Gelé : `ml.split_data` refuse d'écraser des partitions existantes.
- Fins de ligne LF forcées, pour que les hash soient identiques sous Windows et Linux.
- Les hash complets sont dans `data/splits/split_manifest.json`.

**Ensemble actif : D2 depuis le scénario A (phase 14)** (`data/train/train.csv`, 7 000 lignes, 237 pannes, SHA-256 `7d63e964…e005bb`, hash DVC `239950c6…0ae5`), construit par `python -m ml.build_training_set --version D2` = D1 + réserve. D1 (4 900 lignes, SHA-256 identique à `train_pool_d1`) a été l'ensemble actif des phases 2 à 13 et reste reproductible (`--version D1`, ou `git checkout` d'un commit antérieur puis `dvc checkout`). Validation et test sont restés gelés (SHA-256 vérifiés avant et après les scénarios).

## 6. Constats de l'EDA utiles à la modélisation (calculés sur D1 uniquement)

- Les corrélations avec la cible sont faibles (Pearson |r| ≤ 0,19 ; Spearman |ρ| ≤ 0,17), mais le risque se concentre aux **extrêmes** :
  - décile de couple le plus élevé : plus de 18 % de pannes ;
  - décile de vitesse le plus bas : plus de 16 % ;
  - usure au-delà d'environ 200 min : plus de 13 %.
- Taux de panne par type de produit : L 3,9 %, M 3,0 %, H 1,7 %.
- Les mécanismes de génération documentés pour **HDF, PWF et OSF** se vérifient à **100 %** sur D1 : écart de température, puissance, produit usure × couple. Toute ligne qui respecte l'une de ces règles est en panne.
- TWF n'est que partiellement prévisible ; RNF est aléatoire.
- Les variables `temp_diff`, `power_w` et `strain` sont candidates au feature engineering (décision en phase 3, sur la validation).

## 7. Reproduire

```powershell
python -m ml.download_data                      # download + SHA-256 check
python -m ml.validate_data --stage raw          # raw validation report
python -m ml.split_data                         # one-time frozen split (refuses to overwrite)
python -m ml.build_training_set --version D1    # active training set
python -m ml.validate_data --stage all          # validate raw, splits and training set
```
