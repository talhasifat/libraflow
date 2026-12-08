locals {
  aws_region   = "us-east-2"
  project_tags = jsondecode(file("${path.module}/../project-tags.json"))
  name_prefix  = "${local.project_tags.Owner}-${local.project_tags.Project}"

  office_cidr      = "119.148.18.62/32"
  k3s_pod_cidr     = "10.42.0.0/16"
  k3s_service_cidr = "10.43.0.0/16"

  reserved_cidrs = setunion(var.additional_reserved_cidrs, toset([
    local.office_cidr,
    local.k3s_pod_cidr,
    local.k3s_service_cidr,
    "192.168.56.0/24", # Default Vagrant host-only network.
    "10.0.2.0/24",     # Default VirtualBox NAT network.
    "172.17.0.0/16",   # Conventional Docker bridge.
  ]))

  vpc_prefix     = split("/", var.vpc_cidr)[1]
  subnet_prefix  = split("/", var.public_subnet_cidr)[1]
  vpc_network    = split("/", var.vpc_cidr)[0]
  subnet_network = split("/", var.public_subnet_cidr)[0]

  # IPv4 CIDRs overlap if either network contains the other's first address.
  overlapping_cidrs = [
    for cidr in local.reserved_cidrs : cidr
    if try(
      cidrhost("${split("/", cidr)[0]}/${local.vpc_prefix}", 0) == local.vpc_network ||
      cidrhost("${local.vpc_network}/${split("/", cidr)[1]}", 0) == split("/", cidr)[0],
      false
    )
  ]

  application_components = toset([
    "frontend",
    "user-service",
    "book-service",
    "loan-service",
    "notification-service",
  ])
}
