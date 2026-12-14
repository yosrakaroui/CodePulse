variable "aws_region" {
  description = "AWS region where the demo resources will be created."
  type        = string
  default     = "us-east-1"
}

variable "instance_type" {
  description = "EC2 instance type for the CodePulse demo."
  type        = string
  default     = "t3.medium"
}

variable "ssh_allowed_cidr" {
  description = "Your public IPv4 address in CIDR notation, for example 203.0.113.10/32. SSH is never opened to the world."
  type        = string

  validation {
    condition     = can(cidrnetmask(var.ssh_allowed_cidr)) && split("/", var.ssh_allowed_cidr)[1] == "32"
    error_message = "ssh_allowed_cidr must be one IPv4 address with a /32 mask."
  }
}

variable "key_name" {
  description = "Existing EC2 key pair provided by AWS Learner Lab."
  type        = string
  default     = "vockey"
}
