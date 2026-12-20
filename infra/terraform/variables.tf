variable "aws_region" {
  description = "Région AWS du déploiement MaintenanceOps."
  type        = string
  default     = "eu-west-3"
}

variable "environment" {
  description = "Nom de l'environnement déployé."
  type        = string
  default     = "prod"
}

variable "instance_type" {
  description = "Type EC2 du nœud K3s. t3.medium = 4 Gio, minimum plausible. t3.large = 8 Gio, recommandé pour app + monitoring."
  type        = string
  default     = "t3.large"

  validation {
    condition     = contains(["t3.medium", "t3.large", "t3.xlarge"], var.instance_type)
    error_message = "Choisir t3.medium, t3.large ou t3.xlarge pour garder assez de mémoire pour K3s et le monitoring."
  }
}

variable "root_volume_gb" {
  description = "Taille du volume racine gp3 en Gio."
  type        = number
  default     = 30

  validation {
    condition     = var.root_volume_gb >= 20
    error_message = "Le volume racine doit faire au moins 20 Gio."
  }
}

variable "ssh_public_key" {
  description = "Clé publique SSH d'administration. Ne jamais mettre de clé privée dans Terraform."
  type        = string
}

variable "allowed_ssh_cidrs" {
  description = "CIDR autorisés à se connecter en SSH, par exemple [\"203.0.113.10/32\"]."
  type        = list(string)

  validation {
    condition     = length(var.allowed_ssh_cidrs) > 0 && !contains(var.allowed_ssh_cidrs, "0.0.0.0/0")
    error_message = "Restreindre SSH à au moins un CIDR précis, jamais 0.0.0.0/0."
  }
}

variable "artifact_bucket_name" {
  description = "Nom globalement unique du bucket S3 privé pour DVC, MLflow et les bundles acceptés."
  type        = string
}

variable "github_repository" {
  description = "Dépôt GitHub au format proprietaire/depot, utilisé pour la confiance OIDC."
  type        = string

  validation {
    condition     = can(regex("^[^/]+/[^/]+$", var.github_repository))
    error_message = "github_repository doit être au format proprietaire/depot."
  }
}

variable "create_github_oidc_provider" {
  description = "Créer le fournisseur OIDC GitHub dans le compte AWS. Mettre false s'il existe déjà."
  type        = bool
  default     = true
}

variable "github_oidc_thumbprint" {
  description = "Empreinte du certificat OIDC GitHub, requise seulement si create_github_oidc_provider vaut true."
  type        = string
  default     = ""
}
