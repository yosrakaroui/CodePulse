data "aws_vpc" "default" {
  default = true
}

data "aws_subnets" "default" {
  filter {
    name   = "vpc-id"
    values = [data.aws_vpc.default.id]
  }
}

data "aws_ami" "ubuntu_2404" {
  most_recent = true
  owners      = ["099720109477"]

  filter {
    name   = "name"
    values = ["ubuntu/images/hvm-ssd-gp3/ubuntu-noble-24.04-amd64-server-*"]
  }

  filter {
    name   = "architecture"
    values = ["x86_64"]
  }

  filter {
    name   = "virtualization-type"
    values = ["hvm"]
  }
}

resource "aws_security_group" "codepulse_demo" {
  name_prefix = "codepulse-demo-"
  description = "CodePulse demo: HTTP publicly, SSH only from the configured personal IP."
  vpc_id      = data.aws_vpc.default.id

  ingress {
    description = "HTTP application entry point"
    from_port   = 80
    to_port     = 80
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  ingress {
    description = "SSH restricted to the configured IPv4 address"
    from_port   = 22
    to_port     = 22
    protocol    = "tcp"
    cidr_blocks = [var.ssh_allowed_cidr]
  }

  egress {
    description = "Allow outbound updates and image builds"
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = {
    Name      = "codepulse-demo"
    Project   = "CodePulse"
    ManagedBy = "Terraform"
  }
}

resource "aws_instance" "codepulse_demo" {
  ami                         = data.aws_ami.ubuntu_2404.id
  instance_type               = var.instance_type
  subnet_id                   = data.aws_subnets.default.ids[0]
  vpc_security_group_ids      = [aws_security_group.codepulse_demo.id]
  key_name                    = var.key_name
  associate_public_ip_address = true

  root_block_device {
    volume_type           = "gp3"
    volume_size           = 30
    delete_on_termination = true
    encrypted             = true
  }

  user_data                   = file("${path.module}/user-data.sh")
  user_data_replace_on_change = true

  tags = {
    Name      = "codepulse-demo"
    Project   = "CodePulse"
    ManagedBy = "Terraform"
  }
}

resource "aws_eip" "codepulse_demo" {
  domain   = "vpc"
  instance = aws_instance.codepulse_demo.id

  tags = {
    Name      = "codepulse-demo"
    Project   = "CodePulse"
    ManagedBy = "Terraform"
  }
}
