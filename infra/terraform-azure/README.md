# Terraform Azure — MaintenanceOps

Ce dossier prépare le déploiement cloud de MaintenanceOps sur **Azure for Students** :
une machine virtuelle Linux Ubuntu 24.04 avec **K3s**, un réseau privé, une adresse
IP publique statique et un compte de stockage privé pour les artefacts.

Le dossier `infra/terraform/` d'origine, prévu pour AWS, est conservé comme historique.
Le chemin actif est Azure, choisi parce que l'offre étudiante donne un crédit sans carte
bancaire. Objectif strict : **0 euro de poche**, rester dans le crédit étudiant, ne jamais
passer à un abonnement payant à l'usage.

## Ressources décrites

- Groupe de ressources `rg-maintenanceops-prod`, région `francecentral` par défaut.
- Réseau virtuel `10.42.0.0/16`, sous-réseau `10.42.1.0/24`.
- Groupe de sécurité réseau : ports 80 et 443 publics, port 22 réservé aux adresses
  IP déclarées dans `allowed_ssh_cidrs` (validation qui interdit `0.0.0.0/0`).
- Adresse IP publique statique Standard, interface réseau.
- VM `Standard_B2ms` par défaut (2 vCPU, 8 Gio), tailles autorisées `Standard_B2s`,
  `Standard_B2ms`, `Standard_B4ms`. Disque système 30 Gio Standard SSD.
- Connexion SSH par clé uniquement, utilisateur `azureuser`, identité gérée par Azure.
- `cloud-init.yaml` installe K3s au premier démarrage, kubeconfig en mode 600,
  certificat TLS avec l'adresse IP publique en SAN.
- Compte de stockage privé, TLS 1.2 minimum, aucun accès public aux blobs,
  versioning activé, conteneurs privés `dvc`, `mlflow` et `releases`.
- La VM accède au stockage via son identité gérée, sans clé écrite dans le code.

## Avant tout apply

1. Confirmer l'abonnement Azure for Students et le crédit restant dans le portail.
2. Créer une alerte de budget sur l'abonnement.
3. Vérifier la disponibilité de `Standard_B2ms` en `francecentral` et son coût estimé
   pour la durée de démonstration. Si la taille ou la région n'est pas disponible dans
   le crédit étudiant, s'arrêter et décider avec Imane.
4. Copier `terraform.tfvars.example` en `terraform.tfvars` et remplir la clé publique
   SSH et l'adresse IP d'administration. Ne jamais commiter `terraform.tfvars`.
5. Lancer `terraform init` puis `terraform plan`, capturer le plan, le montrer à Imane.
6. Lancer `terraform apply` **uniquement après son feu vert explicite**.
7. Relancer `terraform plan` : le second plan doit indiquer aucun changement.

## Commandes

```powershell
cd infra\terraform-azure
terraform init
terraform plan
# apply seulement après le feu vert explicite d'Imane
terraform apply
terraform plan
terraform output
```

## Destruction après l'évaluation

Après la soutenance, détruire les ressources pour arrêter toute consommation de crédit :

```powershell
terraform destroy
```

Ne pas détruire avant l'évaluation sans décision explicite d'Imane.

## Variables GitHub à créer après l'apply

- `AZURE_CLIENT_ID`, `AZURE_TENANT_ID`, `AZURE_SUBSCRIPTION_ID` : identité OIDC du
  workflow CD, sans secret client de longue durée.
- `AZURE_RESOURCE_GROUP` : valeur de la sortie `resource_group`.
- `AZURE_VM_NAME` : `vm-maintenanceops-k3s`.
- `PUBLIC_URL` : `http://<public_ip>` ou le nom de domaine si un domaine est choisi.
