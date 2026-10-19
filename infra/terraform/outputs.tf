output "public_edge_elastic_ip" {
  description = "Static Public IPv4 address for your .dev DNS A records (@, *, grafana) and GitHub Actions BASTION_HOST secret"
  value       = aws_eip.public_edge.public_ip
}

output "private_core_internal_ip" {
  description = "Internal VPC IPv4 address of the Private Core EC2 instance (use for GitHub Actions PRIVATE_HOST secret and Nginx upstream)"
  value       = aws_instance.private_core.private_ip
}

output "s3_media_bucket_name" {
  description = "S3 Bucket name for article images (set as S3_BUCKET_NAME in .env)"
  value       = aws_s3_bucket.media.id
}

output "cloudfront_cdn_domain" {
  description = "CloudFront distribution domain name (or LocalStack endpoint when enable_cloudfront = false)"
  value       = var.enable_cloudfront ? aws_cloudfront_distribution.media_cdn[0].domain_name : "localhost:4566"
}

output "cdn_base_url" {
  description = "Full HTTPS CloudFront CDN base URL (or LocalStack S3 bucket base URL when enable_cloudfront = false)"
  value       = var.enable_cloudfront ? "https://${aws_cloudfront_distribution.media_cdn[0].domain_name}" : "${var.localstack_endpoint}/${aws_s3_bucket.media.id}"
}

output "sns_deploy_alerts_topic_arn" {
  description = "AWS SNS Topic ARN for production CI/CD deployment notifications"
  value       = aws_sns_topic.deploy_alerts.arn
}

output "ssh_proxyjump_command" {
  description = "One-line SSH ProxyJump command to connect directly to the Private Core EC2 instance (Amazon Linux 2023)"
  value       = "ssh -J ec2-user@${aws_eip.public_edge.public_ip} ec2-user@${aws_instance.private_core.private_ip}"
}

output "dbeaver_ssh_tunnel_summary" {
  description = "Connection parameters for DBeaver SSH Tunnel to PostgreSQL in the Private Subnet"
  value = {
    ssh_host         = aws_eip.public_edge.public_ip
    ssh_port         = 22
    ssh_user         = "ec2-user"
    db_internal_host = aws_instance.private_core.private_ip
    db_port          = 5432
  }
}
