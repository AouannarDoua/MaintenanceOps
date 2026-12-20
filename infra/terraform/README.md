# Terraform AWS MaintenanceOps

Ce dossier prépare l'infrastructure AWS de la partie DevOps et Cloud
d'Imane. Rien n'est créé tant que `terraform apply` n'est pas lancé
explicitement après validation du coût et du compte AWS.

## Ce qui sera créé

- Un VPC simple avec un sous-réseau public en `eu-west-3`.
- Une instance EC2 Ubuntu 24.04 avec K3s installé au premier démarrage.
- Une IP publique stable pour le DNS.
- Un groupe de sécurité : 80 et 443 publics, SSH restreint aux CIDR
  déclarés.
- Un bucket S3 privé, versionné et chiffré pour `dvc/`, `mlflow/` et
  `releases/`.
- Deux rôles IAM assumés par GitHub Actions via OIDC, sans clé AWS
  stockée dans GitHub : un rôle CT qui écrit les artefacts, un rôle CD
  qui lit les bundles acceptés et déploie via SSM.

## Dimensionnement

Le handoff DevOps estime la stack complète entre 1,8 et 3,4 Gio de RAM
avant les pics de déploiement. `t3.medium` avec 4 Gio est le minimum
plausible, `t3.large` avec 8 Gio est le choix confortable par défaut.
Vérifier le prix mensuel dans la console AWS avant tout `apply`.

## Utilisation

```powershell
Copy-Item terraform.tfvars.example terraform.tfvars
# Renseigner terraform.tfvars : clé publique SSH, IP autorisée,
# nom de bucket unique, dépôt GitHub et empreinte OIDC si besoin.
terraform init
terraform fmt -check
terraform validate
terraform plan
```

Ne lancer `terraform apply` qu'après relecture du plan et accord
explicite sur le compte AWS et le budget. Le fichier `terraform.tfvars`
et l'état Terraform ne doivent jamais être commités.

Après création, reporter dans les variables GitHub :

- `AWS_REGION` : `eu-west-3`
- `AWS_CD_ROLE_ARN` : sortie `github_cd_role_arn`
- `AWS_CT_ROLE_ARN` : sortie `github_ct_role_arn`
- `K3S_INSTANCE_ID` : sortie `instance_id`
- `ARTIFACT_BUCKET` : sortie `artifact_bucket`

Pointer ensuite le DNS du domaine choisi vers la sortie `public_ip`,
puis déployer les manifestes de `deploy/k8s/`.
