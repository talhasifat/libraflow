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
    key                 = "libraflow/prod/ci-publisher.tfstate"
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

resource "aws_iam_user" "ci_publisher" {
  name                 = "trainee-30260-libraflow-ci"
  permissions_boundary = "arn:aws:iam::072262450408:policy/BJIT-ACADEMY-YSD6-DEVOPS-CLOUD-TRAINEES-BOUNDARY"
  tags                 = { Name = "trainee-30260-libraflow-ci" }
}

resource "aws_iam_user_policy" "ci_publisher" {
  name   = "trainee-30260-libraflow-ecr-publish"
  user   = aws_iam_user.ci_publisher.name
  policy = file("${path.module}/../../../../jenkins/ecr-publisher-policy.json")
}
