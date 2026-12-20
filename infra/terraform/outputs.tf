output "public_ip" {
  description = "Adresse IP publique stable du nœud K3s, à pointer dans le DNS."
  value       = aws_eip.k3s.public_ip
}

output "instance_id" {
  description = "Identifiant EC2 du nœud K3s, utilisé par le workflow CD via SSM."
  value       = aws_instance.k3s.id
}

output "artifact_bucket" {
  description = "Bucket S3 privé des artefacts DVC, MLflow et bundles."
  value       = aws_s3_bucket.artifacts.bucket
}

output "github_ct_role_arn" {
  description = "ARN du rôle OIDC Continuous Training à mettre dans les variables GitHub."
  value       = aws_iam_role.github_ct.arn
}

output "github_cd_role_arn" {
  description = "ARN du rôle OIDC Continuous Deployment à mettre dans les variables GitHub."
  value       = aws_iam_role.github_cd.arn
}

output "ssh_command" {
  description = "Commande SSH d'administration, avec la clé privée correspondant à ssh_public_key."
  value       = "ssh ubuntu@${aws_eip.k3s.public_ip}"
}
