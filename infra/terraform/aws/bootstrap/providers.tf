locals {
  project_tags = jsondecode(file("${path.module}/../project-tags.json"))
}

provider "aws" {
  region              = "us-east-2"
  allowed_account_ids = [var.aws_account_id]

  default_tags {
    tags = local.project_tags
  }
}
