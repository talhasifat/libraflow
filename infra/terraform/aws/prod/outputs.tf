output "network" {
  description = "Network placement and security group for the future production EC2 instance."
  value = {
    vpc_id                = aws_vpc.prod.id
    vpc_cidr              = aws_vpc.prod.cidr_block
    public_subnet_id      = aws_subnet.public.id
    public_subnet_cidr    = aws_subnet.public.cidr_block
    availability_zone     = aws_subnet.public.availability_zone
    internet_gateway_id   = aws_internet_gateway.prod.id
    public_route_table_id = aws_route_table.public.id
    app_security_group_id = aws_security_group.app.id
    k3s_pod_cidr          = local.k3s_pod_cidr
    k3s_service_cidr      = local.k3s_service_cidr
  }
}

output "ec2_identity" {
  description = "Role and instance profile for the future production node."
  value = {
    role_name                = aws_iam_role.app.name
    role_arn                 = aws_iam_role.app.arn
    instance_profile_name    = aws_iam_instance_profile.app.name
    instance_profile_arn     = aws_iam_instance_profile.app.arn
    permissions_boundary_arn = data.aws_iam_policy.boundary.arn
  }
}

output "ecr_repositories" {
  description = "Private application repositories by Helm component key."
  value = {
    for component, repo in aws_ecr_repository.app : component => {
      name = repo.name
      arn  = repo.arn
      url  = repo.repository_url
    }
  }
}
