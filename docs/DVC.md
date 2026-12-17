# Versionnement des données et pipeline DVC

> Phase 10, mise en place le 2026-12-17. DVC 3.67.1, Python 3.12.10, Windows 11. Tous les résultats ci-dessous ont été **mesurés** ; les preuves sont dans [evidence/phase10/](evidence/phase10/).

## 1. Ce qui est versionné, et où

| Élément | Versionné par | Fichier dans Git |
|---|---|---|
| Fichier brut UCI `data/raw/ai4i2020.csv` | DVC (`dvc add`) | `data/raw/ai4i2020.csv.dvc` |
| 4 partitions figées `data/splits/{train_pool_d1, train_pool_reserve, validation, test}.csv` | DVC (`dvc add`), **jamais régénérées** | `data/splits/*.csv.dvc` + `split_manifest.json` |
| Jeu d'entraînement actif `data/train/train.csv` (D1, puis D2 au scénario A) | DVC (`dvc add`) | `data/train/train.csv.dvc` + `manifest.json` |
| Données préparées `data/processed/*.csv` | sorties du pipeline (cache DVC) | `dvc.lock` |
| Modèle `models/model.joblib` + `models/metadata.json` | sorties du pipeline (cache DVC) | `dvc.lock` |
| Rapports `reports/validation/train*.json`, `reports/metrics/validation.json`, figures `eval_*.png` | sorties `cache: false` | les fichiers eux-mêmes (petits, lisibles en revue) |
| Paramètres | Git | `params.yaml` (sections `features` et `model` suivies par le stage `train`) |

Aucune ligne de données ni aucun modèle n'est dans Git. Les manifestes JSON committés ne contiennent que des comptages et des SHA-256. Les fichiers de données sont ignorés **par extension** (`/data/**/*.csv`) : une règle `/data/raw/*` ferait sauter le dossier entier à DVC, qui ne verrait plus les pointeurs `.dvc` (défaut rencontré et corrigé, voir §6).

## 2. Pipeline (`dvc.yaml`)

```text
data/train/train.csv.dvc ─┬─> validate ──> prepare ──> train ──> evaluate
data/splits/validation ───┤                  ▲           ▲
data/splits/test ─────────┘ (disjonction seulement)      params.yaml: features, model
```

| Stage | Commande | Lit | Produit |
|---|---|---|---|
| `validate` | `python -m ml.validate_data --stage train` | train, validation, **test (uniquement pour prouver qu'aucune ligne de test n'est dans l'entraînement)** | `reports/validation/train.json`, `train_isolation.json` |
| `prepare` | `python -m ml.prepare_data` | train, validation, rapports de validation (impose l'ordre) | `data/processed/{train,validation}.csv` |
| `train` | `python -m ml.train` | données préparées, `manifest.json`, `params.yaml` | `models/model.joblib`, `models/metadata.json` |
| `evaluate` | `python -m ml.evaluate` | modèle, validation préparée | `reports/metrics/validation.json` (métriques DVC), 3 figures (plots DVC) |

- **Le jeu de test n'entre dans aucun stage d'entraînement, d'évaluation ou de sélection.** Un test unitaire (`tests/unit/test_dvc_pipeline.py`) le vérifie sur `dvc.yaml`. L'évaluation finale sur le test est un script séparé, lancé une seule fois en phase 14 après le gel des décisions.
- La **sélection et la promotion ne sont pas des stages DVC** : elles dépendent du champion MLflow et ne sont pas reproductibles à partir des seuls fichiers (voir [CONTINUOUS_TRAINING.md](CONTINUOUS_TRAINING.md)).
- `metadata.json` contient maintenant `dvc_hash` : le hash DVC (md5) du fichier d'entraînement, **seulement s'il correspond au pointeur `.dvc`** (sinon `null` et un avertissement : une donnée modifiée sans `dvc add` ne reçoit jamais un hash qui ne la décrit pas).

## 3. Commandes

Avec l'environnement virtuel du projet **activé** (les stages appellent `python`) :

```powershell
.\.venv\Scripts\Activate.ps1
dvc pull              # récupère données, partitions et sorties depuis le remote
dvc status            # "Data and pipelines are up to date." si rien n'a changé
dvc repro             # ne relance que les stages dont une dépendance a changé
dvc metrics show      # métriques de validation du modèle courant
dvc params diff       # paramètres modifiés depuis le dernier commit
dvc dag               # graphe du pipeline
dvc push              # envoie le cache vers le remote
```

**Changer de données (scénario A, D1 → D2)** :

```powershell
python -m ml.build_training_set --version D2   # D2 = D1 + réserve (partitions figées)
dvc add data/train/train.csv                   # nouveau hash dans train.csv.dvc
dvc repro
git add data/train/train.csv.dvc data/train/manifest.json dvc.lock reports/
git commit -m "data: train on D2"
dvc push
```

**Changer de configuration (scénario B, C1 → C2)** : modifier `model.max_depth` et `model.config_name` dans `params.yaml`, puis `dvc repro` (seuls `train` et `evaluate` sont relancés) et commit.

## 4. Remote

- **Remote local temporaire** (S3 d'Imane pas encore disponible) : `var/dvc-remote/`, ignoré par Git. Il est configuré dans `.dvc/config.local`, **non committé**, pour ne publier aucun chemin de la machine :

  ```powershell
  dvc remote add --local -d localremote "$PWD\var\dvc-remote"
  ```

- **Intégration S3 future (Imane)** : une seule commande, committée cette fois (aucun secret : l'authentification passe par OIDC dans GitHub Actions ou par le profil AWS local) :

  ```powershell
  dvc remote add -d s3 s3://<bucket>/dvc
  dvc remote modify s3 region eu-west-3
  dvc push -r s3        # première copie depuis le cache local
  ```

  Droits nécessaires au rôle CT : `s3:GetObject`, `s3:PutObject`, `s3:ListBucket` sur le préfixe `dvc/` (voir [DEVOPS_HANDOFF.md §8](DEVOPS_HANDOFF.md)). Volume mesuré : 7 objets, **392 Ko** dans le remote pour l'état actuel (D1 + C1).

## 5. Reproductibilité (mesurée le 2026-12-17)

| Vérification | Résultat |
|---|---|
| `dvc repro` sur l'état existant (C1, D1, `random_state=42`) | modèle **identique octet pour octet** au modèle stable servi : SHA-256 `b08daf0e…486f0`, 144 494 octets |
| Métriques de validation | identiques à la phase 4 : F1 macro 0,7705, rappel 0,8235, AP 0,8087, Brier 0,0370, FN 9, FP 56 |
| Second `dvc repro` | « Data and pipelines are up to date. » (aucun stage relancé) |
| **Clone neuf** → `dvc pull` → `dvc status` / `dvc repro` | à jour, modèle restauré avec le même SHA-256 |
| Clone neuf → `dvc repro -f` (réentraînement complet) | même SHA-256 `b08daf0e…`, mêmes métriques ; seul `metadata.json` change (date d'entraînement et commit, attendu) |
| `dvc status -c` | cache et remote synchronisés |

Preuves : [dvc_checks.txt](evidence/phase10/dvc_checks.txt), [clone_reproducibility.txt](evidence/phase10/clone_reproducibility.txt).

Le modèle stable n'a pas été modifié : le bundle servi par l'API (`bundle/`) est inchangé, et le pipeline DVC reproduit exactement le même artefact.

## 6. Défaut rencontré

Le premier `dvc push` n'a envoyé que 4 objets sur 7 alors que `dvc status -c` affichait « in sync » : DVC ignorait les pointeurs de `data/raw/` et `data/splits/`, parce que le `.gitignore` contenait `/data/raw/*`, et le moteur d'ignore de DVC considère alors le **dossier** comme ignoré. Correction : ignorer les fichiers de données par extension. Un test empêche le retour d'une règle `/data/<dossier>/*`.
