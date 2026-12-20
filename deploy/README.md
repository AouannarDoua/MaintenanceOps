# MaintenanceOps — Déploiement Kubernetes et monitoring

Ce dossier contient les manifestes Kubernetes préparés par Imane pour déployer MaintenanceOps sur K3s.

## Contenu

- `k8s/base/` : namespace, API FastAPI, frontend Nginx, services, PVC SQLite et Ingress Traefik.
- `k8s/monitoring/` : Prometheus, Alertmanager et Grafana avec dashboard MaintenanceOps.

## Choix importants

- Le service backend s'appelle `api`, car le Nginx du frontend transmet `/api` vers `api:8000`.
- L'API a un seul réplica et la stratégie `Recreate`, car l'historique utilise SQLite sur un volume `ReadWriteOnce`.
- Le frontend a deux réplicas et une mise à jour sans indisponibilité.
- Les sondes utilisent `/ready` pour la disponibilité du modèle et `/health` pour la vie du processus.
- Les ressources de l'API suivent les mesures du document de passation : demande 250m CPU et 256Mi, limite 1 CPU et 512Mi.
- Prometheus collecte `/metrics` toutes les 15 secondes.
- Les alertes couvrent l'API inaccessible, le modèle non chargé, les prédictions invalides répétées et les échecs de stockage de l'historique.

## Avant le déploiement réel

1. Publier les images dans le registre choisi.
2. Remplacer les images `maintenanceops-api:local` et `maintenanceops-frontend:local` par les images du registre, idéalement avec leur digest immuable.
3. Remplacer `maintenanceops.example.com` dans l'Ingress par le vrai nom DNS.
4. Ajouter TLS avec cert-manager lorsque le domaine est connu.
5. Créer le secret Grafana hors Git :

```bash
kubectl -n maintenanceops create secret generic grafana-admin \
  --from-literal=admin-user=admin \
  --from-literal=admin-password='REPLACE_ME'
```

## Application des manifestes

```bash
kubectl apply -k deploy/k8s/base
kubectl apply -k deploy/k8s/monitoring
kubectl -n maintenanceops get pods,services,ingress,pvc
kubectl -n maintenanceops rollout status deployment/api
kubectl -n maintenanceops rollout status deployment/frontend
```

## Accès local aux interfaces de supervision

```bash
kubectl -n maintenanceops port-forward service/grafana 3000:3000
kubectl -n maintenanceops port-forward service/prometheus 9090:9090
kubectl -n maintenanceops port-forward service/alertmanager 9093:9093
```

- Grafana : `http://localhost:3000`
- Prometheus : `http://localhost:9090`
- Alertmanager : `http://localhost:9093`

## Rollback manuel

```bash
kubectl -n maintenanceops rollout history deployment/api
kubectl -n maintenanceops rollout undo deployment/api
kubectl -n maintenanceops rollout status deployment/api
```

Le workflow CD automatisera ce rollback si les smoke tests échouent après un déploiement.
