output "instance_id" {
  description = "EC2 instance identifier."
  value       = aws_instance.codepulse_demo.id
}

output "elastic_ip" {
  description = "Stable public IPv4 address for the demo."
  value       = aws_eip.codepulse_demo.public_ip
}

output "security_group_id" {
  description = "Security group attached to the EC2 instance."
  value       = aws_security_group.codepulse_demo.id
}
