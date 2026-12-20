# Versions Terraform et fournisseur Azure.
# Aucune ressource n'est créée par ce fichier : il déclare seulement les outils.
terraform {
  required_version = ">= 1.6.0"

  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 4.0"
    }
  }

  # État distant recommandé plus tard (compte de stockage Azure dédié, accès privé).
  # À activer seulement après création manuelle du backend et accord d'Imane :
  # backend "azurerm" {}
}

provider "azurerm" {
  features {}
  # L'abonnement est lu depuis la connexion Azure CLI / OIDC, jamais écrit en dur ici.
}
