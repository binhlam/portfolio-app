variable "aws_region" {
  description = "AWS region for all regional resources (Frankfurt)"
  type        = string
  default     = "eu-central-1"
}

variable "project_name" {
  description = "Project prefix for naming AWS resources"
  type        = string
  default     = "portfolio"
}

variable "environment" {
  description = "Deployment environment label"
  type        = string
  default     = "prod"
}

variable "vpc_cidr" {
  description = "CIDR block for the Portfolio VPC"
  type        = string
  default     = "10.0.0.0/16"
}

variable "public_subnet_cidr" {
  description = "CIDR block for the Public Subnet (Edge Nginx + NAT + Bastion)"
  type        = string
  default     = "10.0.1.0/24"
}

variable "private_subnet_cidr" {
  description = "CIDR block for the Private Subnet (FastAPI + PostgreSQL + Central Grafana Hub)"
  type        = string
  default     = "10.0.2.0/24"
}

variable "admin_ip_cidr" {
  description = "Your public IPv4 CIDR (e.g., 203.0.113.50/32) allowed for SSH Bastion access. Set to 0.0.0.0/0 if GitHub Actions dynamic runners also SSH directly."
  type        = string
  default     = "0.0.0.0/0"
}

variable "ssh_public_key" {
  description = "SSH public key string (e.g. ssh-ed25519 AAAA...) to register as the EC2 key pair for Bastion and Private EC2"
  type        = string
}

variable "domain_name" {
  description = "Primary .dev custom domain name (e.g., lbapps.dev)"
  type        = string
  default     = "lbapps.dev"
}

variable "alert_email" {
  description = "Optional email address to subscribe to the AWS SNS deployment alerts topic"
  type        = string
  default     = ""
}

variable "public_instance_type" {
  description = "EC2 instance type for Public Edge Proxy + Linux NAT + SSH Bastion (ARM64 Graviton)"
  type        = string
  default     = "t4g.nano"
}

variable "private_instance_type" {
  description = "EC2 instance type for Private Core App + PostgreSQL 16 + Central Monitoring Hub"
  type        = string
  default     = "t3.small"
}

variable "private_root_volume_size_gb" {
  description = "Root EBS gp3 volume size (GB) for Private Core EC2"
  type        = number
  default     = 25
}

variable "use_localstack" {
  description = "Set to true when testing Terraform locally against LocalStack (http://localhost:4566)"
  type        = bool
  default     = false
}

variable "localstack_endpoint" {
  description = "LocalStack edge endpoint URL when use_localstack = true"
  type        = string
  default     = "http://localhost:4566"
}

variable "enable_cloudfront" {
  description = "Provision CloudFront distribution and Origin Access Control (set to false on LocalStack Free tier)"
  type        = bool
  default     = true
}

