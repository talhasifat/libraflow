locals {
  project_tags = jsondecode(file("${path.module}/project-tags.json"))
  name_prefix  = "${local.project_tags.Owner}-${local.project_tags.Project}"
}
