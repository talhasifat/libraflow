variable "prod_ami_id" {
  description = "Pinned Canonical Ubuntu Server 24.04 LTS amd64 gp3 AMI ID from us-east-2."
  type        = string
  default     = "ami-05ae021d2a6f8d5a2" # Canonical's verified 2026-12-05 image in Ohio.
  nullable    = false

  validation {
    condition     = can(regex("^ami-[0-9a-f]{17}$", var.prod_ami_id))
    error_message = "Set prod_ami_id to the verified Ubuntu 24.04 AMI ID in us-east-2."
  }
}

data "aws_ami" "prod_ubuntu" {
  owners = ["099720109477"] # Canonical's public AMI publisher in the AWS partition.

  filter {
    name   = "image-id"
    values = [var.prod_ami_id]
  }

  filter {
    name   = "name"
    values = ["ubuntu/images/hvm-ssd-gp3/ubuntu-noble-24.04-amd64-server-*"]
  }

  filter {
    name   = "state"
    values = ["available"]
  }
}

locals {
  prod_registry      = "${var.aws_account_id}.dkr.ecr.${local.aws_region}.amazonaws.com"
  prod_storage_class = "libraflow-local-retain"

  prod_user_data = "#cloud-config\n${yamlencode({
    ssh_pwauth = false
    apt = {
      primary  = [{ arches = ["amd64"], uri = "https://archive.ubuntu.com/ubuntu" }]
      security = [{ arches = ["amd64"], uri = "https://security.ubuntu.com/ubuntu" }]
    }
    write_files = [
      {
        path        = "/etc/rancher/k3s/config.yaml"
        permissions = "0600"
        content = yamlencode({
          cluster-cidr          = local.k3s_pod_cidr
          service-cidr          = local.k3s_service_cidr
          secrets-encryption    = true
          write-kubeconfig-mode = "0600"
          kubelet-arg = [
            "image-credential-provider-config=/etc/rancher/k3s/ecr-credential-provider.yaml",
            "image-credential-provider-bin-dir=/usr/local/libexec/libraflow",
            "system-reserved=cpu=200m,memory=512Mi",
            "kube-reserved=cpu=100m,memory=256Mi",
          ]
        })
      },
      {
        path        = "/etc/rancher/k3s/ecr-credential-provider.yaml"
        permissions = "0600"
        content = yamlencode({
          apiVersion = "kubelet.config.k8s.io/v1"
          kind       = "CredentialProviderConfig"
          providers = [{
            name                 = "ecr-credential-provider"
            matchImages          = [local.prod_registry]
            defaultCacheDuration = "1h"
            apiVersion           = "credentialprovider.kubelet.k8s.io/v1"
          }]
        })
      },
      {
        path        = "/etc/libraflow/platform.yaml"
        permissions = "0644"
        content = join("\n---\n", [
          yamlencode({
            apiVersion = "v1"
            kind       = "Namespace"
            metadata = {
              name   = "libraflow-prod"
              labels = { "pod-security.kubernetes.io/enforce" = "baseline" }
            }
          }),
          yamlencode({
            apiVersion        = "storage.k8s.io/v1"
            kind              = "StorageClass"
            metadata          = { name = local.prod_storage_class }
            provisioner       = "rancher.io/local-path"
            reclaimPolicy     = "Retain"
            volumeBindingMode = "WaitForFirstConsumer"
          }),
        ])
      },
      {
        path        = "/usr/local/sbin/libraflow-bootstrap"
        permissions = "0750"
        content     = file("${path.module}/cloud-init/bootstrap.sh")
      },
    ]
    runcmd = [["/usr/local/sbin/libraflow-bootstrap"]]
  })}"
}

# RunInstances creates the primary ENI with the ephemeral public IPv4. The
# template supplies EC2's launch-time tag specification for that interface.
resource "aws_launch_template" "app" {
  name = "${local.name_prefix}-lt-app-01"

  metadata_options {
    http_endpoint               = "enabled"
    http_tokens                 = "required"
    http_put_response_hop_limit = 1
    http_protocol_ipv6          = "disabled"
    instance_metadata_tags      = "disabled"
  }

  tag_specifications {
    resource_type = "network-interface"
    tags          = merge(local.project_tags, { Name = "${local.name_prefix}-eni-app-01" })
  }

  tags = {
    Name = "${local.name_prefix}-lt-app-01"
  }
}

resource "aws_instance" "app" {
  ami                         = data.aws_ami.prod_ubuntu.id
  instance_type               = "t3a.medium"
  subnet_id                   = aws_subnet.public.id
  associate_public_ip_address = true
  vpc_security_group_ids      = [aws_security_group.app.id]
  iam_instance_profile        = aws_iam_instance_profile.app.name
  user_data                   = local.prod_user_data
  user_data_replace_on_change = true

  launch_template {
    id      = aws_launch_template.app.id
    version = tostring(aws_launch_template.app.latest_version)
  }

  credit_specification {
    cpu_credits = "standard"
  }

  metadata_options {
    http_endpoint               = "enabled"
    http_tokens                 = "required"
    http_put_response_hop_limit = 1
    http_protocol_ipv6          = "disabled"
    instance_metadata_tags      = "disabled"
  }

  root_block_device {
    volume_type           = "gp3"
    volume_size           = 30
    encrypted             = true
    delete_on_termination = true
  }

  # volume_tags travel in RunInstances, so ownership is set at creation.
  volume_tags = merge(local.project_tags, { Name = "${local.name_prefix}-ebs-root-01" })

  tags = {
    Name = "${local.name_prefix}-ec2-app-01"
  }

  depends_on = [
    aws_route.internet,
    aws_route_table_association.public,
    aws_iam_role_policy.session_manager,
    aws_iam_role_policy.ecr_pull,
  ]
}
