terraform {
  required_version = ">= 1.9.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
}

variable "region" {
  type    = string
  default = "us-east-1"
}

variable "project_name" {
  type = string
  validation {
    condition     = can(regex("^retail-demo-[a-z0-9-]{6,30}$", var.project_name))
    error_message = "Use a unique retail-demo- prefix with 6-30 lowercase letters, digits or hyphens."
  }
}

provider "aws" {
  region = var.region
  default_tags {
    tags = {
      Project   = var.project_name
      ManagedBy = "Terraform"
      Lifecycle = "ephemeral-demo"
    }
  }
}

data "aws_caller_identity" "current" {}
data "aws_availability_zones" "available" { state = "available" }
data "aws_ssm_parameter" "ami" {
  name = "/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64"
}

resource "aws_vpc" "demo" {
  cidr_block           = "10.87.0.0/24"
  enable_dns_support   = true
  enable_dns_hostnames = true
}

resource "aws_internet_gateway" "demo" { vpc_id = aws_vpc.demo.id }

resource "aws_subnet" "demo" {
  vpc_id                  = aws_vpc.demo.id
  cidr_block              = "10.87.0.0/26"
  availability_zone       = data.aws_availability_zones.available.names[0]
  map_public_ip_on_launch = true
}

resource "aws_route_table" "demo" {
  vpc_id = aws_vpc.demo.id
  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.demo.id
  }
}

resource "aws_route_table_association" "demo" {
  subnet_id      = aws_subnet.demo.id
  route_table_id = aws_route_table.demo.id
}

resource "aws_security_group" "demo" {
  name   = var.project_name
  vpc_id = aws_vpc.demo.id
  # No inbound rules: even the public IP cannot reach SSH or the application.
  # Outbound access installs packages and reaches SSM and image registries.
  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

resource "aws_ecr_repository" "api" {
  name                 = var.project_name
  image_tag_mutability = "IMMUTABLE"
  force_delete         = true # User-requested disposable demo, including its image.
  image_scanning_configuration { scan_on_push = true }
}

resource "aws_iam_role" "host" {
  name = var.project_name
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow", Action = "sts:AssumeRole", Principal = { Service = "ec2.amazonaws.com" }
    }]
  })
}

resource "aws_iam_role_policy_attachment" "ssm" {
  role       = aws_iam_role.host.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

resource "aws_iam_role_policy" "runtime" {
  role = aws_iam_role.host.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      { Effect = "Allow", Action = ["ecr:GetAuthorizationToken"], Resource = "*" },
      { Effect = "Allow", Action = ["ecr:BatchGetImage", "ecr:GetDownloadUrlForLayer", "ecr:BatchCheckLayerAvailability"], Resource = aws_ecr_repository.api.arn },
      { Effect = "Allow", Action = ["ssm:GetParameter"], Resource = "arn:aws:ssm:${var.region}:${data.aws_caller_identity.current.account_id}:parameter/${var.project_name}/runtime" }
    ]
  })
}

resource "aws_iam_instance_profile" "host" {
  name = var.project_name
  role = aws_iam_role.host.name
}

resource "aws_instance" "demo" {
  ami                                  = data.aws_ssm_parameter.ami.value
  instance_type                        = "t3.medium"
  subnet_id                            = aws_subnet.demo.id
  vpc_security_group_ids               = [aws_security_group.demo.id]
  iam_instance_profile                 = aws_iam_instance_profile.host.name
  instance_initiated_shutdown_behavior = "terminate"
  user_data                            = file("${path.module}/bootstrap.sh")
  user_data_replace_on_change          = true
  credit_specification { cpu_credits = "standard" }
  metadata_options {
    http_tokens                 = "required"
    http_put_response_hop_limit = 1
  }
  root_block_device {
    volume_type           = "gp3"
    volume_size           = 20
    encrypted             = true
    delete_on_termination = true
  }
  depends_on = [aws_iam_role_policy_attachment.ssm, aws_iam_role_policy.runtime, aws_route_table_association.demo]
}

output "instance_id" { value = aws_instance.demo.id }
output "repository_url" { value = aws_ecr_repository.api.repository_url }
output "parameter_name" { value = "/${var.project_name}/runtime" }
output "region" { value = var.region }
