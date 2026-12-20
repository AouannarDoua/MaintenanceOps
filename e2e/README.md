# MaintenanceOps — Tests E2E Playwright

Ces tests vérifient l'application complète déployée, frontend Nginx et API FastAPI, dans un vrai navigateur Chromium.

## Prérequis

Lancer d'abord l'application depuis la racine du projet :

```powershell
docker compose up -d --build
```

L'application doit répondre sur `http://localhost:8080`.

## Installation et exécution

```powershell
cd e2e
npm install
npx playwright install chromium
npm test
```

Pour voir le navigateur pendant les tests :

```powershell
npm run test:headed
```

Pour ouvrir le rapport HTML après une exécution :

```powershell
npm run report
```

## Tester un autre environnement

```powershell
$env:E2E_BASE_URL = "https://example.com"
npm test
```

## Scénarios couverts

- chargement du dashboard et état opérationnel ;
- navigation vers les six pages ;
- rejet d'une prédiction invalide ;
- prédiction valide avec les valeurs de référence et stockage dans l'historique ;
- historique et lien d'export CSV ;
- performances et informations du modèle chargé ;
- santé du système ;
- accès à `/api/health`, `/api/ready` et `/api/metrics` à travers le proxy du frontend.
