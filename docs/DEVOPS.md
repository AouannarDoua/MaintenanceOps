# MaintenanceOps — DevOps & Cloud

Ce document décrit la partie DevOps & Cloud réalisée par Imane. Le contrat technique fourni par Doua se trouve dans `docs/DEVOPS_HANDOFF.md`. Le journal de preuves et les captures destinées au rapport se trouvent dans `docs/evidence/devops/RAPPORT_PREUVES_DEVOPS.md`.

## Architecture locale Docker

```text
Navigateur
    |
    | http://localhost:8080
    v
Frontend Nginx
    |-- fichiers statiques React
    |-- /api/* -> api:8000/*
                         |
                         v
                    FastAPI + bundle du modèle
                         |
                         v
                    Volume SQLite /app/var
```

## Prérequis

- Docker Desktop démarré.
- Bundle du modèle présent dans `bundle/`.

Si le bundle est absent, le générer localement depuis la racine du projet :

```powershell
.\.venv\Scripts\Activate.ps1
python -m ml.download_data
python -m ml.split_data
python -m ml.build_training_set --version D1
python -m ml.validate_data --stage all
python -m ml.prepare_data
python -m ml.train
python -m ml.evaluate --no-figures
python -m ml.package
```

## Lancement

```powershell
docker compose config
docker compose build
docker compose up -d
docker compose ps
```

- Application : `http://localhost:8080`
- Santé API : `http://localhost:8000/health`
- Disponibilité du modèle : `http://localhost:8000/ready`
- Documentation API : `http://localhost:8000/docs`
- Métriques Prometheus : `http://localhost:8000/metrics`

## Vérification

```powershell
python scripts/smoke_test.py --frontend-url http://localhost:8080
docker compose logs --tail=100
```

## Arrêt

```powershell
docker compose down
```

L'historique SQLite est conservé dans le volume Docker `api-data`. La commande suivante supprime aussi ce volume et doit donc être utilisée uniquement si la perte de l'historique local est acceptée :

```powershell
docker compose down -v
```

## Choix techniques

- Image backend `python:3.12-slim`, dépendances limitées à `requirements.txt`.
- Bundle du modèle embarqué dans l'image backend, sans téléchargement au démarrage.
- Un seul worker Uvicorn par conteneur ; la montée en charge se fera par réplicas Kubernetes.
- Utilisateur non-root dans le conteneur backend.
- Build frontend multi-étapes : Node sert uniquement à construire les fichiers statiques.
- Nginx sert React, gère les routes du navigateur et transmet `/api` au service `api`.
- Le frontend attend que `/ready` réponde correctement avant de démarrer dans Docker Compose.
