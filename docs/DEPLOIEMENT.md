# MaintenanceOps — Déploiement DevOps et Cloud

Partie DevOps et Cloud réalisée par Imane Berrada. Application et ML par Doua Aouannar.

## URL publique

http://maintenanceops.9.205.153.140.nip.io

- Santé : http://maintenanceops.9.205.153.140.nip.io/api/health
- Prêt : http://maintenanceops.9.205.153.140.nip.io/api/ready
- Carte du modèle : http://maintenanceops.9.205.153.140.nip.io/api/model-card

Exemple de prédiction valide :

```bash
curl -X POST http://maintenanceops.9.205.153.140.nip.io/api/predict \
  -H "Content-Type: application/json" \
  -d '{"product_type":"M","air_temperature":300,"process_temperature":310,"rotational_speed":1500,"torque":40,"tool_wear":100}'
```

Réponse : classe prédite, score de risque non calibré, version du modèle `C1-b08daf0ec92d`. Une entrée invalide renvoie 422 avec le détail des champs, puis une entrée valide réussit à nouveau.

## Architecture déployée

- Azure for Students, crédit étudiant de 100 $, sans carte bancaire, 0 € à la charge de l'équipe.
- Terraform `infra/terraform-azure/` : groupe de ressources, réseau virtuel, sous-réseau, NSG, IP publique statique, VM Ubuntu 24.04 `Standard_B2ms` en Denmark East, compte de stockage privé avec conteneurs `dvc`, `mlflow`, `releases`, identité managée et rôle d'accès au stockage.
- K3s installé par cloud-init sur la VM. Ingress Traefik, accès externe par le nom nip.io ci-dessus.
- Manifestes `deploy/k8s/base/` : namespace, API 1 réplica avec PVC SQLite, sondes `/ready` et `/health`, limites de ressources, frontend 2 réplicas, Ingress.
- Monitoring `deploy/k8s/monitoring/` : Prometheus, Grafana avec dashboard provisionné, Alertmanager. Secret administrateur Grafana créé dans le cluster, hors Git.
- Images GHCR publiées depuis `main` et déployées par digest immuable.

## Traçabilité

Commit `main` `2793f08` → CI GitHub Actions verte → publication GHCR → digests → pods K3s.

- CI : https://github.com/AouannarDoua/MaintenanceOps/actions/runs/50621897563
- Publication : https://github.com/AouannarDoua/MaintenanceOps/actions/runs/50622517446
- API : `ghcr.io/aouannardoua/maintenanceops-api@sha256:30ce295e607339f3312cf5618b68d34b95aca3427c7f25aa7ec6783699308c17`
- Frontend : `ghcr.io/aouannardoua/maintenanceops-frontend@sha256:6552826c03f40dba16606c5ed9f3426d2af757bc1e7c2a24219faf345bedd6fc`

## Tester

```powershell
docker compose up -d --build
python scripts/smoke_test.py --frontend-url http://localhost:8080
cd e2e; npm test
```

CI GitHub Actions : tests backend et couverture, checks frontend et Vitest, build Docker, smoke tests, Playwright E2E, SonarQube Cloud. Un échec bloque la livraison.

## Construire et publier

Le merge dans `main` déclenche la CI, puis le workflow `Publish images` publie les images API et frontend dans GHCR avec le SHA du commit comme tag et les digests dans le résumé du run.

## Déployer

```powershell
cd infra/terraform-azure
terraform init
terraform plan -out=tfplan
terraform apply tfplan
terraform plan   # second plan : No changes
```

Variables dans `terraform.tfvars`, non commité : région, taille de VM, clé publique SSH, IP autorisée en /32 pour SSH. Exemple sans secret dans le dépôt.

Puis sur la VM, par SSH :

```bash
sudo k3s kubectl apply -f deploy/k8s/base/namespace.yaml
sudo k3s kubectl apply -f deploy/k8s/base/api.yaml -f deploy/k8s/base/frontend.yaml
sudo k3s kubectl -n maintenanceops set image deployment/api api=ghcr.io/aouannardoua/maintenanceops-api@sha256:...
sudo k3s kubectl -n maintenanceops set image deployment/frontend frontend=ghcr.io/aouannardoua/maintenanceops-frontend@sha256:...
sudo k3s kubectl apply -f deploy/k8s/base/ingress.yaml
sudo k3s kubectl -n maintenanceops rollout status deployment/api
sudo k3s kubectl -n maintenanceops rollout status deployment/frontend
```

Monitoring, après création du secret Grafana hors Git :

```bash
sudo k3s kubectl -n maintenanceops create secret generic grafana-admin \
  --from-literal=admin-user=admin --from-literal=admin-password='MOT_DE_PASSE_HORS_GIT'
sudo k3s kubectl apply -f deploy/k8s/monitoring/prometheus.yaml \
  -f deploy/k8s/monitoring/alertmanager.yaml -f deploy/k8s/monitoring/grafana.yaml
```

## Retour arrière et suppression

```bash
sudo k3s kubectl -n maintenanceops rollout undo deployment/frontend
sudo k3s kubectl -n maintenanceops rollout status deployment/frontend
```

Suppression complète après évaluation, pour préserver le crédit étudiant :

```powershell
cd infra/terraform-azure
terraform destroy
```

## Coût estimé

VM B2ms, disque 30 Gio, IP publique statique et stockage : environ 2 $ par jour sur le crédit étudiant de 100 $, soit 0 € payé par l'équipe. Destruction après évaluation.

## Preuves

Journal complet avec captures expliquées : `docs/evidence/devops/RAPPORT_PREUVES_DEVOPS.md`, captures dans `docs/evidence/devops/screenshots/`.
