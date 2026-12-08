data "aws_iam_policy" "boundary" {
  arn = var.permissions_boundary_arn
}

resource "aws_iam_role" "app" {
  name                 = "${local.name_prefix}-role-app"
  description          = "LibraFlow production EC2 Session Manager and ECR pull role"
  permissions_boundary = data.aws_iam_policy.boundary.arn

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "ec2.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })

  tags = {
    Name = "${local.name_prefix}-role-app"
  }
}

resource "aws_iam_instance_profile" "app" {
  name = "${local.name_prefix}-profile-app"
  role = aws_iam_role.app.name

  tags = {
    Name = "${local.name_prefix}-profile-app"
  }
}

resource "aws_iam_role_policy" "session_manager" {
  name = "${local.name_prefix}-policy-ssm-session"
  role = aws_iam_role.app.name

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = "RegisterAndUpdateProjectInstance"
        Effect   = "Allow"
        Action   = "ssm:UpdateInstanceInformation"
        Resource = "arn:aws:ec2:${local.aws_region}:${var.aws_account_id}:instance/*"
        Condition = {
          StringEquals = {
            "aws:ResourceTag/Owner"       = local.project_tags.Owner
            "aws:ResourceTag/Project"     = local.project_tags.Project
            "aws:ResourceTag/Environment" = local.project_tags.Environment
          }
        }
      },
      {
        Sid    = "SessionChannels"
        Effect = "Allow"
        Action = [
          "ssmmessages:CreateControlChannel",
          "ssmmessages:CreateDataChannel",
          "ssmmessages:OpenControlChannel",
          "ssmmessages:OpenDataChannel",
        ]
        # Message Gateway actions have no resource ARN type.
        Resource  = "*"
        Condition = { StringEquals = { "aws:RequestedRegion" = local.aws_region } }
      },
    ]
  })
}

resource "aws_iam_role_policy" "ecr_pull" {
  name = "${local.name_prefix}-policy-ecr-pull"
  role = aws_iam_role.app.name

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "RegistryAuthentication"
        Effect = "Allow"
        Action = "ecr:GetAuthorizationToken"
        # ECR issues registry tokens before a repository is selected.
        Resource  = "*"
        Condition = { StringEquals = { "aws:RequestedRegion" = local.aws_region } }
      },
      {
        Sid    = "PullApplicationImages"
        Effect = "Allow"
        Action = [
          "ecr:BatchCheckLayerAvailability",
          "ecr:BatchGetImage",
          "ecr:GetDownloadUrlForLayer",
        ]
        Resource = [for repo in aws_ecr_repository.app : repo.arn]
      },
    ]
  })
}
