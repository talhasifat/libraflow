terraform {
  backend "s3" {
    region               = "us-east-2"
    key                  = "libraflow/prod/terraform.tfstate"
    workspace_key_prefix = "libraflow/prod/workspaces"
    use_lockfile         = true
    encrypt              = true
  }
}
