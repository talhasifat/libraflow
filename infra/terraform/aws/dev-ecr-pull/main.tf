terraform {
  required_version = ">= 1.10, < 2.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "= 6.75.0"
    }
  }

  backend "s3" {
    bucket              = "trainee-30260-libraflow-s3-iac-state"
    region              = "us-east-2"
    key                 = "libraflow/dev/dev-ecr-pull.tfstate"
    allowed_account_ids = ["072262450408"]
    use_lockfile        = true
    encrypt             = true
  }
}

provider "aws" {
  region              = "us-east-2"
  allowed_account_ids = ["072262450408"]

  default_tags {
    tags = jsondecode(file("${path.module}/../project-tags.json"))
  }
}

resource "aws_iam_user" "dev_pull" {
  name                 = "trainee-30260-libraflow-dev-ecr-pull"
  permissions_boundary = "arn:aws:iam::072262450408:policy/BJIT-ACADEMY-YSD6-DEVOPS-CLOUD-TRAINEES-BOUNDARY"
  tags                 = { Name = "trainee-30260-libraflow-dev-ecr-pull" }
}

resource "aws_iam_user_policy" "dev_pull" {
  name   = "trainee-30260-libraflow-dev-ecr-read"
  user   = aws_iam_user.dev_pull.name
  policy = file("${path.module}/../../../../jenkins/dev-ecr-pull-policy.json")
}
