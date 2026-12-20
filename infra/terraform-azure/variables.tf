# Variables du déploiement Azure MaintenanceOps.
# Les valeurs réelles vont dans terraform.tfvars (jamais commité).

variable "environment" {
  description = "Nom de l'environnement."
  type        = string
  default     = "prod"
}

variable "location" {
  description = "Région Azure. France Central par défaut, à confirmer selon le crédit étudiant et la disponibilité de la taille de VM."
  type        = string
  default     = "francecentral"
}

variable "resource_group_name" {
  description = "Nom du groupe de ressources Azure."
  type        = string
  default     = "rg-maintenanceops-prod"
}

variable "vm_size" {
  description = "Taille de la VM K3s. B2ms = 2 vCPU / 8 Gio, adaptée à la pile complète avec monitoring."
  type        = string
  default     = "Standard_B2ms"

  validation {
    condition     = contains(["Standard_B2s", "Standard_B2ms", "Standard_B4ms"], var.vm_size)
    error_message = "Taille autorisée : Standard_B2s, Standard_B2ms ou Standard_B4ms, pour rester dans le crédit étudiant."
  }
}

variable "admin_username" {
  description = "Utilisateur administrateur de la VM, connexion par clé SSH uniquement."
  type        = string
  default     = "azureuser"
}

variable "ssh_public_key" {
  description = "Clé publique SSH autorisée sur la VM. Jamais de clé privée dans Terraform ou Git."
  type        = string
}

variable "allowed_ssh_cidrs" {
  description = "Adresses IP publiques autorisées en SSH, au format CIDR, par exemple [\"203.0.113.10/32\"]."
  type        = list(string)

  validation {
    condition     = length(var.allowed_ssh_cidrs) > 0
    error_message = "Indiquer au moins une adresse IP autorisée en SSH."
  }

  validation {
    condition     = !contains(var.allowed_ssh_cidrs, "0.0.0.0/0") && !contains(var.allowed_ssh_cidrs, "::/0")
    error_message = "SSH ouvert à tout Internet (0.0.0.0/0) est interdit."
  }
}

variable "root_volume_gb" {
  description = "Taille du disque système en Gio."
  type        = number
  default     = 30

  validation {
    condition     = var.root_volume_gb >= 20 && var.root_volume_gb <= 64
    error_message = "Disque système entre 20 et 64 Gio pour rester dans le crédit étudiant."
  }
}

variable "storage_account_name" {
  description = "Nom globalement unique du compte de stockage des artefacts DVC, MLflow et releases. Minuscules et chiffres uniquement, 3 à 24 caractères."
  type        = string

  validation {
    condition     = can(regex("^[a-z0-9]{3,24}$", var.storage_account_name))
    error_message = "Nom de compte de stockage : 3 à 24 caractères, minuscules et chiffres uniquement."
  }
}

variable "tags" {
  description = "Étiquettes supplémentaires appliquées aux ressources."
  type        = map(string)
  default     = {}
}
