# Déploiement Azure — MaintenanceOps

Guide de déploiement cloud de MaintenanceOps sur **Azure for Students**, préparé pendant
qu'Imane se repose. Aucune ressource n'a été créée à la rédaction de ce guide, aucun
paiement n'a eu lieu, et aucun commit n'a été fait pour ces fichiers.

Règle de coût stricte : **0 euro de poche**. On reste dans le crédit étudiant de
100 dollars, on ne saisit aucune carte bancaire, et on ne passe jamais à un abonnement
payant à l'usage. Si Azure demande une carte ou une conversion payante, on s'arrête.

## Prérequis

- Abonnement **Azure for Students** actif, crédit confirmé dans le portail Azure.
- Alerte de budget créée sur l'abonnement avant tout déploiement.
- Azure CLI connecté au bon compte personnel, Terraform 1.6 ou plus récent.
- Clé SSH publique prête, adresse IP publique du poste d'administration connue.
- Images GHCR publiques déjà publiées, avec leurs digests immuables.
- Manifestes Kubernetes existants dans `deploy/k8s/`, inchangés.

## Étape 1 — Vérifier le crédit et le budget

Dans le portail Azure, vérifier le nom de l'offre, le crédit restant et la date
d'expiration. Créer une alerte de budget, par exemple à 50 %, 80 % et 100 % du crédit.
Capturer la page du crédit et l'alerte pour le journal de preuves, données personnelles
masquées.

## Étape 2 — Terraform : plan, puis apply après feu vert

```powershell
cd infra\terraform-azure
Copy-Item terraform.tfvars.example terraform.tfvars
# Remplir terraform.tfvars : clé publique SSH, IP d'administration, nom de stockage unique.
terraform init
terraform plan
```

Capturer le plan, vérifier le coût estimé de la VM `Standard_B2ms` en `francecentral`
pour la durée de démonstration, et le montrer à Imane. Lancer `terraform apply`
**uniquement après son feu vert explicite**, puis relancer `terraform plan` : le second
plan doit indiquer aucun changement. Capturer les deux plans et les sorties
(`public_ip`, `resource_group`, `storage_account`, commande SSH).

## Étape 3 — Premier déploiement Kubernetes

Se connecter en SSH à la VM, vérifier K3s, puis appliquer les manifestes existants en
remplaçant les images locales par les images GHCR avec digest :

```bash
sudo KUBECONFIG=/etc/rancher/k3s/k3s.yaml kubectl get nodes
sudo KUBECONFIG=/etc/rancher/k3s/k3s.yaml kubectl apply -k deploy/k8s/base
sudo KUBECONFIG=/etc/rancher/k3s/k3s.yaml kubectl -n maintenanceops set image \
  deployment/api api=ghcr.io/aouannardoua/maintenanceops-api@sha256:<digest-api>
sudo KUBECONFIG=/etc/rancher/k3s/k3s.yaml kubectl -n maintenanceops set image \
  deployment/frontend frontend=ghcr.io/aouannardoua/maintenanceops-frontend@sha256:<digest-frontend>
sudo KUBECONFIG=/etc/rancher/k3s/k3s.yaml kubectl -n maintenanceops rollout status deployment/api
sudo KUBECONFIG=/etc/rancher/k3s/k3s.yaml kubectl -n maintenanceops rollout status deployment/frontend
```

Créer le secret Grafana hors Git, jamais dans un fichier commité :

```bash
kubectl -n maintenanceops create secret generic grafana-admin \
  --from-literal=admin-user=admin \
  --from-literal=admin-password='<mot-de-passe-choisi-hors-git>'
kubectl apply -k deploy/k8s/monitoring
```

Sans nom de domaine, l'URL de démonstration est `http://<public_ip>`. Si l'enseignant
exige HTTPS et un domaine, décider avec Imane avant d'ajouter DNS et certificats.

## Étape 4 — Vérification publique

Depuis une autre machine que la VM, vérifier et capturer :

- la page web avec son URL visible ;
- une prédiction valide avec la version du modèle ;
- une entrée invalide qui renvoie une erreur 4xx explicite ;
- une nouvelle prédiction valide qui réussit ensuite ;
- `GET /health`, `GET /ready` et `GET /model-card` cohérents avec `POST /predict` ;
- le smoke test : `python scripts/smoke_test.py --frontend-url http://<public_ip>`.

## Étape 5 — Déploiements suivants par le workflow CD Azure

Le workflow `.github/workflows/cd-azure.yml` se connecte à Azure par OIDC, met à jour
les images par digest via Azure Run Command, attend la fin des rollouts, lance le smoke
test public et revient automatiquement à la version précédente en cas d'échec.

Variables GitHub à créer après l'apply, sans secret de longue durée :

- `AZURE_CLIENT_ID`, `AZURE_TENANT_ID`, `AZURE_SUBSCRIPTION_ID` ;
- `AZURE_RESOURCE_GROUP`, `AZURE_VM_NAME`, `PUBLIC_URL`.

## Retour arrière manuel

```bash
sudo KUBECONFIG=/etc/rancher/k3s/k3s.yaml kubectl -n maintenanceops rollout undo deployment/api
sudo KUBECONFIG=/etc/rancher/k3s/k3s.yaml kubectl -n maintenanceops rollout undo deployment/frontend
sudo KUBECONFIG=/etc/rancher/k3s/k3s.yaml kubectl -n maintenanceops rollout status deployment/api
```

Vérifier ensuite une prédiction valide sur l'URL publique et capturer le résultat.

## Preuves à capturer

Chaque étape va dans `docs/evidence/devops/RAPPORT_PREUVES_DEVOPS.md` avec l'action,
le résultat attendu, le résultat observé et le lien vers le code ou l'exécution :
crédit étudiant, alerte de budget, plan Terraform, apply, second plan sans changement,
nœud K3s, pods et services, suppression d'un pod de test et son remplacement,
déploiement d'une nouvelle version, retour arrière, URL publique depuis une autre
machine, et traçabilité commit, exécution GitHub Actions, image GHCR par digest et pod
actif. Aucune capture avec mot de passe, code, jeton ou donnée personnelle.

## Destruction après l'évaluation

Après la soutenance, arrêter la consommation de crédit :

```powershell
cd infra\terraform-azure
terraform destroy
```

Ne pas détruire avant l'évaluation sans décision explicite d'Imane. Documenter la
destruction dans le rapport final.
