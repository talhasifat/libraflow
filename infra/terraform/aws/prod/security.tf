resource "aws_security_group" "app" {
  name        = "${local.name_prefix}-sg-app"
  description = "LibraFlow production node access"
  vpc_id      = aws_vpc.prod.id

  # Set an empty list explicitly to remove office ingress when the flag is disabled.
  ingress = var.enable_office_https ? [{
    description      = "HTTPS from the BJIT office after TLS is configured"
    protocol         = "tcp"
    from_port        = 443
    to_port          = 443
    cidr_blocks      = [local.office_cidr]
    ipv6_cidr_blocks = []
    prefix_list_ids  = []
    security_groups  = []
    self             = false
  }] : []

  egress {
    description = "HTTPS for AWS APIs, registries and package repositories"
    protocol    = "tcp"
    from_port   = 443
    to_port     = 443
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = {
    Name = "${local.name_prefix}-sg-app"
  }
}
