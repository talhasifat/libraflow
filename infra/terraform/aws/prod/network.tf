resource "aws_vpc" "prod" {
  cidr_block           = var.vpc_cidr
  enable_dns_hostnames = true
  enable_dns_support   = true

  tags = {
    Name = "${local.name_prefix}-vpc-main"
  }

  lifecycle {
    precondition {
      condition     = length(local.overlapping_cidrs) == 0
      error_message = "The VPC overlaps reserved networks: ${join(", ", local.overlapping_cidrs)}."
    }
  }
}

resource "aws_subnet" "public" {
  vpc_id                  = aws_vpc.prod.id
  cidr_block              = var.public_subnet_cidr
  availability_zone       = var.availability_zone
  map_public_ip_on_launch = false

  tags = {
    Name = "${local.name_prefix}-subnet-public-${substr(var.availability_zone, -1, 1)}"
  }

  lifecycle {
    precondition {
      condition = try(
        tonumber(local.subnet_prefix) >= tonumber(local.vpc_prefix) &&
        cidrhost("${local.subnet_network}/${local.vpc_prefix}", 0) == local.vpc_network,
        false
      )
      error_message = "The public subnet must be entirely within the VPC CIDR."
    }
  }
}

resource "aws_internet_gateway" "prod" {
  vpc_id = aws_vpc.prod.id

  tags = {
    Name = "${local.name_prefix}-igw-main"
  }
}

resource "aws_route_table" "public" {
  vpc_id = aws_vpc.prod.id

  tags = {
    Name = "${local.name_prefix}-rtb-public"
  }
}

resource "aws_route" "internet" {
  route_table_id         = aws_route_table.public.id
  destination_cidr_block = "0.0.0.0/0"
  gateway_id             = aws_internet_gateway.prod.id
}

resource "aws_route_table_association" "public" {
  subnet_id      = aws_subnet.public.id
  route_table_id = aws_route_table.public.id
}
