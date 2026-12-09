resource "aws_security_group" "app" {
  name        = "${local.name_prefix}-sg-app"
  description = "LibraFlow production node access"
  vpc_id      = aws_vpc.prod.id

  # Manage both directions inline on the existing, tagged group.
  ingress = [
    for rule in [
      { port = 80, enabled = var.enable_office_http, description = "Office HTTP application access" },
      { port = 443, enabled = var.enable_office_https, description = "Office HTTPS application access" },
      ] : {
      description      = rule.description
      protocol         = "tcp"
      from_port        = rule.port
      to_port          = rule.port
      cidr_blocks      = sort(tolist(var.office_cidr_blocks))
      ipv6_cidr_blocks = []
      prefix_list_ids  = []
      security_groups  = []
      self             = false
    } if rule.enabled
  ]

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

  lifecycle {
    precondition {
      condition     = !(var.enable_office_http || var.enable_office_https) || length(var.office_cidr_blocks) > 0
      error_message = "Set office_cidr_blocks to the approved office public IPv4 ranges before enabling inbound HTTP or HTTPS."
    }
  }
}
