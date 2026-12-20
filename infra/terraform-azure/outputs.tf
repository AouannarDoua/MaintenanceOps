# Sorties utiles après un apply validé par Imane.

output "public_ip" {
  description = "Adresse IP publique statique de la VM K3s, URL de démonstration sans nom de domaine."
  value       = azurerm_public_ip.main.ip_address
}

output "vm_id" {
  description = "Identifiant Azure de la VM, utile pour le workflow CD Azure Run Command."
  value       = azurerm_linux_virtual_machine.main.id
}

output "resource_group" {
  description = "Groupe de ressources Azure."
  value       = azurerm_resource_group.main.name
}

output "storage_account" {
  description = "Compte de stockage privé des artefacts DVC, MLflow et releases."
  value       = azurerm_storage_account.artifacts.name
}

output "ssh_command" {
  description = "Commande SSH vers la VM, depuis une adresse IP déclarée dans allowed_ssh_cidrs."
  value       = "ssh ${var.admin_username}@${azurerm_public_ip.main.ip_address}"
}
