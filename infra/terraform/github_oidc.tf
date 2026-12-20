resource "aws_iam_openid_connect_provider" "github" {
  count = var.create_github_oidc_provider ? 1 : 0

  url             = "https://token.actions.githubusercontent.com"
  client_id_list  = ["sts.amazonaws.com"]
  thumbprint_list = [var.github_oidc_thumbprint]

  lifecycle {
    precondition {
      condition     = length(var.github_oidc_thumbprint) > 0
      error_message = "Renseigner github_oidc_thumbprint ou mettre create_github_oidc_provider à false si le fournisseur existe déjà."
    }
  }
}

data "aws_iam_openid_connect_provider" "github" {
  count = var.create_github_oidc_provider ? 0 : 1
  url   = "https://token.actions.githubusercontent.com"
}

locals {
  github_oidc_provider_arn = var.create_github_oidc_provider ? aws_iam_openid_connect_provider.github[0].arn : data.aws_iam_openid_connect_provider.github[0].arn
  github_subjects = [
    "repo:${var.github_repository}:ref:refs/heads/main",
    "repo:${var.github_repository}:environment:production",
  ]
}

data "aws_iam_policy_document" "github_assume" {
  statement {
    effect  = "Allow"
    actions = ["sts:AssumeRoleWithWebIdentity"]

    principals {
      type        = "Federated"
      identifiers = [local.github_oidc_provider_arn]
    }

    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:sub"
      values   = local.github_subjects
    }
  }
}

resource "aws_iam_role" "github_ct" {
  name               = "maintenanceops-${var.environment}-github-ct"
  assume_role_policy = data.aws_iam_policy_document.github_assume.json
  description        = "Continuous Training: écrit les artefacts DVC, MLflow et bundles acceptés dans S3."
}

resource "aws_iam_role_policy" "github_ct" {
  name = "maintenanceops-${var.environment}-github-ct-s3"
  role = aws_iam_role.github_ct.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = "ListArtifactPrefixes"
        Effect   = "Allow"
        Action   = ["s3:ListBucket"]
        Resource = aws_s3_bucket.artifacts.arn
        Condition = {
          StringLike = {
            "s3:prefix" = ["dvc/*", "mlflow/*", "releases/*"]
          }
        }
      },
      {
        Sid    = "WriteArtifacts"
        Effect = "Allow"
        Action = [
          "s3:GetObject",
          "s3:PutObject",
          "s3:AbortMultipartUpload",
          "s3:ListMultipartUploadParts",
        ]
        Resource = [
          "${aws_s3_bucket.artifacts.arn}/dvc/*",
          "${aws_s3_bucket.artifacts.arn}/mlflow/*",
          "${aws_s3_bucket.artifacts.arn}/releases/*",
        ]
      },
    ]
  })
}

resource "aws_iam_role" "github_cd" {
  name               = "maintenanceops-${var.environment}-github-cd"
  assume_role_policy = data.aws_iam_policy_document.github_assume.json
  description        = "Continuous Deployment: lit un bundle accepté et déploie sur le nœud K3s via SSM."
}

resource "aws_iam_role_policy" "github_cd" {
  name = "maintenanceops-${var.environment}-github-cd-deploy"
  role = aws_iam_role.github_cd.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = "ReadAcceptedBundles"
        Effect   = "Allow"
        Action   = ["s3:GetObject"]
        Resource = "${aws_s3_bucket.artifacts.arn}/releases/*"
      },
      {
        Sid    = "DeployOnK3sNode"
        Effect = "Allow"
        Action = [
          "ssm:SendCommand",
          "ssm:GetCommandInvocation",
          "ssm:ListCommandInvocations",
        ]
        Resource = [
          aws_instance.k3s.arn,
          "arn:aws:ssm:${var.aws_region}::document/AWS-RunShellScript",
        ]
      },
    ]
  })
}
