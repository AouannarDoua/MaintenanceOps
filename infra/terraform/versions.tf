terraform {
  required_version = ">= 1.6.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }

  # État distant recommandé, à activer après création du bucket d'état :
  # backend "s3" {
  #   bucket       = "maintenanceops-terraform-state"
  #   key          = "maintenanceops/prod/terraform.tfstate"
  #   region       = "eu-west-3"
  #   encrypt      = true
  #   use_lockfile = true
  # }
}

provider "aws" {
  region = var.aws_region

  default_tags {
    tags = {
      Project     = "MaintenanceOps"
      Environment = var.environment
      ManagedBy   = "Terraform"
      Owner       = "Imane Berrada"
    }
  }
}
