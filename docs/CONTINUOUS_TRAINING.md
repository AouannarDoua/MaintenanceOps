# Continuous Training, politique de promotion et contrat CT → CD

> Phase 12, 2026-12-17. Code : [`ml/ct.py`](../ml/ct.py), [`ml/tracking.py`](../ml/tracking.py), [`ml/promotion.py`](../ml/promotion.py), workflow [`.github/workflows/ct.yml`](../.github/workflows/ct.yml). Les résultats des scénarios A à D sont dans [SCENARIOS.md](SCENARIOS.md).

## 1. Déclenchement : ce qui réentraîne, ce qui ne réentraîne pas

| Fichiers modifiés depuis le dernier état | Catégorie | Réentraînement |
|---|---|---|
| `data/**/*.dvc`, `data/*/manifest.json` | données (ex. D1 → D2) | **oui** |
| `params.yaml`, `dvc.yaml` | configuration (ex. C1 → C2) | **oui** |
| `ml/**/*.py`, `requirements-ml.txt` | code ML | **oui** |
| `promotion_policy.yaml` | politique | **non** : signalé ; une politique ne change que par une nouvelle `policy_version` justifiée |
| tout le reste (docs, frontend, API, tests, `dvc.lock`, `reports/`) | autre | **non** (scénario C) |

Double filtre : le filtre `paths` du workflow (GitHub ne lance même pas le job), puis `ml.ct` qui reclasse lui-même les fichiers (`git diff --name-only <avant> <après>`). Commande seule : `python -m ml.ct detect --base <ref>`.

## 2. Un cycle CT (`python -m ml.ct run --base <ref>`)

1. **Détection** (§1). Sans déclencheur : statut `skipped`, aucun entraînement, aucun run MLflow.
2. **Traçabilité** : refus (`refused`) si des fichiers sources suivis par Git ne sont pas commités, pour que le commit enregistré décrive vraiment le code.
3. **`dvc repro`** : validate → prepare → train → evaluate, **sur le jeu de validation figé**. Le jeu de test n'est jamais lu (sauf par `validate`, pour prouver qu'il ne recoupe pas l'entraînement).
4. **Garde-fous** : toute la suite de tests avec couverture (portes `tests_passed` et `min_test_coverage` 0,90), rapports de validation des données.
5. **Benchmark** des ressources de l'artefact candidat.
6. **Run MLflow** : paramètres, métriques, tags de traçabilité, artefacts.
7. **Décision** : `promotion_policy.yaml` (v1, **figée le 2026-12-17 avant les scénarios**) contre le rapport de validation du champion téléchargé depuis MLflow.
8. **Enregistrement de la décision** sur le run, que le candidat soit **accepté ou refusé** (`promotion_status`, `failed_checks`, `promotion/promotion_decision.json`).
9. **Release** (accepté seulement) : nouvelle version du Model Registry, alias `candidate`, bundle `var/releases/vN` (avec `model_version = vN`), bundle stocké dans le run, payload CT → CD.

Statuts possibles : `skipped`, `refused`, `rejected`, `unchanged` (accepté mais identique octet pour octet au champion : rien à déployer), `accepted`.

Le promotion `candidate` → `champion` n'a lieu **qu'après** le déploiement et un smoke test réussi de cette version précise : `python -m ml.ct confirm --version N --smoke-report smoke.json` refuse un rapport en échec, ou qui n'a pas vérifié le label `vN` **et** le SHA-256 de l'artefact.

## 3. Politique de promotion v1 (inchangée)

Fichier [`promotion_policy.yaml`](../promotion_policy.yaml), justification de chaque seuil dans [MODEL_SELECTION.md](MODEL_SELECTION.md). Un candidat est promu seulement si **tous** les contrôles passent :

| Groupe | Contrôles |
|---|---|
| Protocole | évalué sur `validation` ; seuil de décision 0,5 dans les métadonnées et l'évaluation ; l'évaluation décrit bien cet artefact |
| Portes | validation des données réussie ; tests réussis ; couverture ≥ 0,90 |
| Qualité absolue | F1 macro ≥ 0,70 ; rappel « panne » ≥ 0,70 ; average precision ≥ 0,70 |
| Non-régression (si champion) | même jeu de validation (SHA-256) ; F1 macro ≥ champion − 0,01 ; rappel ≥ champion − 0,02 ; AP ≥ champion − 0,025 |
| Ressources | artefact ≤ 25 Mo ; entraînement ≤ 300 s ; démarrage à froid ≤ 30 s ; latence p95 ≤ 100 ms ; mémoire ≤ 300 Mo ; benchmark du même artefact |

Les seuils n'ont pas été modifiés pendant les phases 11 à 14. Un test unitaire (`tests/unit/test_promotion.py`) fige leurs valeurs.

## 4. Exécution locale (sans infrastructure cloud)

| Rôle dans la cible | Équivalent local utilisé |
|---|---|
| Remote DVC S3 | `var/dvc-remote` (remote local) |
| Serveur MLflow partagé | `mlflow server` sur http://localhost:5000 (`var/mlflow`) |
| Bucket `releases/` | `var/releases/vN` + artefact `bundle/` du run MLflow |
| CD (image, K3s, rollout) | `python -m ml.ct deploy-local --version N --target var/staging/bundle` + redémarrage de l'API de staging (port 8020, base `var/staging/history.db`) |
| Smoke test post-déploiement | `scripts/smoke_test.py --api-url http://127.0.0.1:8020 --expect-model-version vN --expect-sha256 <sha>` |
| Promotion champion | `python -m ml.ct confirm --version N --smoke-report <rapport>` |

Premier cycle réel (2026-12-17) : C1 / D1, **17/17 contrôles** (sans champion, la non-régression est remplacée par `champion_exists` ; corrigé : une version antérieure de ce document indiquait 18), enregistré `v1`, smoke test 12/12 en staging, `champion = v1` (preuves : [evidence/phase11/](evidence/phase11/)). Dès qu'un champion existe, un cycle comporte **20 contrôles** (même jeu de validation que le champion + 3 critères de non-régression).

Scénarios réels de la phase 14 ([SCENARIOS.md](SCENARIOS.md)) : 7 cycles, dont 3 acceptés (v2 en A, v3 en B ; plus v1 au démarrage), 1 `skipped` (C, documentation seule) et 3 refusés : A1 et B1 par la porte « tests » (deux tests figeaient D1 et C1, corrigés pour vérifier les invariants réels), D par 5 critères de métriques (configuration C3 volontairement dégradée). **Champion actuel : v3 (C2/D2).** Leçon : un test qui fige une version de données ou de configuration bloque légitimement le CT ; les tests doivent vérifier des invariants, pas des valeurs d'une version donnée.

## 5. Contrat CT → CD (pour Imane)

Le CT ne déploie rien lui-même. Pour un candidat **accepté**, il produit `ct_cd_payload.json` (et les sorties du job `train-and-decide`) :

| Champ | Exemple réel (v1) | Usage côté CD |
|---|---|---|
| `model_version` | `v1` | tag d'image `model-v1-<sha7>`, `--expect-model-version` du smoke test |
| `registered_model`, `registry_version` | `maintenanceops-failure-classifier`, `1` | vérifier le tag `promotion_status=accepted` de la version |
| `mlflow_run_id` | `b6e5eb93fd2c40d592217c81eba7a86a` | traçabilité ; le bundle est aussi dans `runs:/<id>/bundle` |
| `bundle_s3_uri` (CI) / `bundle_local_path` (local) | `s3://<bucket>/releases/v1/` / `var/releases/v1` | contenu copié dans l'image (`MODEL_DIR`) |
| `bundle_manifest_sha256` | `236623fb…93b6` | SHA-256 de `manifest.json`, qui liste le SHA-256 de chaque fichier du bundle |
| `artifact_sha256` | `b08daf0e…486f0` | `--expect-sha256` du smoke test |
| `git_sha` | commit du cycle CT | tag d'image, annotation du Deployment |

**Le CD doit** : (1) vérifier `manifest.json` (SHA-256 du manifeste puis de chaque fichier) ; (2) vérifier `promotion_status=accepted` sur la version MLflow ; (3) construire l'image avec ce bundle ; (4) déployer ; (5) lancer `scripts/smoke_test.py` avec `--expect-model-version` et `--expect-sha256` ; (6) si le smoke test échoue : rollback (`kubectl rollout undo`), le champion reste inchangé ; (7) s'il réussit : transmettre le rapport JSON au job `promote-champion` (`python -m ml.ct confirm`).

**Garanties contre le déploiement d'un modèle refusé** : un candidat refusé n'est ni enregistré dans le registry (refus codé dans `register_version`), ni packagé, ni publié dans `releases/` ; l'étape de publication du workflow ne s'exécute que si `status == accepted` ; le CD revérifie le tag MLflow et le SHA-256 ; `confirm` exige un smoke test de cette version précise.

## 6. Limites

- Le workflow `ct.yml` n'a **pas encore été exécuté sur GitHub** : il attend l'OIDC AWS, le remote S3, le serveur MLflow partagé et le CD d'Imane (job désactivé tant que `vars.CT_ENABLED` n'est pas `true`). Toute la logique qu'il appelle a été exécutée localement (`python -m ml.ct ...`).
- Le benchmark du CT est plus court que celui de la phase 4 (3 rondes de 300 appels, 3 démarrages à froid) : les limites de ressources ont de larges marges.
- L'historique MLflow local n'est pas migré vers le serveur partagé : il faudra ré-enregistrer le champion par un cycle CT (`--force`) sur l'état courant.
