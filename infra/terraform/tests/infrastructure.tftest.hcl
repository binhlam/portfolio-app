# -------------------------------------------------------------
# TERRAFORM NATIVE UNIT TESTS (Terraform 1.6+)
# Validates module contracts, CIDRs, security rules, and tags
# without creating real cloud resources.
# -------------------------------------------------------------

variables {
  ssh_public_key    = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIGoEXAMPLEPUBLICKEYFORTESTINGPURPOSESONLY user@localhost"
  aws_region        = "eu-central-1"
  project_name      = "portfolio"
  environment       = "test"
  use_localstack    = true
  enable_cloudfront = false
}

run "verify_network_topology" {
  command = plan

  assert {
    condition     = aws_vpc.main.cidr_block == "10.0.0.0/16"
    error_message = "VPC CIDR block must default to 10.0.0.0/16"
  }

  assert {
    condition     = aws_subnet.public.cidr_block == "10.0.1.0/24"
    error_message = "Public subnet CIDR block must be 10.0.1.0/24"
  }

  assert {
    condition     = aws_subnet.private.cidr_block == "10.0.2.0/24"
    error_message = "Private subnet CIDR block must be 10.0.2.0/24"
  }
}

run "verify_storage_and_security_guards" {
  command = plan

  assert {
    condition     = aws_s3_bucket_public_access_block.media.block_public_acls == true
    error_message = "S3 bucket must enforce block_public_acls"
  }

  assert {
    condition     = aws_s3_bucket_public_access_block.media.block_public_policy == true
    error_message = "S3 bucket must enforce block_public_policy"
  }

  assert {
    condition     = aws_s3_bucket_public_access_block.media.ignore_public_acls == true
    error_message = "S3 bucket must enforce ignore_public_acls"
  }

  assert {
    condition     = aws_s3_bucket_public_access_block.media.restrict_public_buckets == true
    error_message = "S3 bucket must enforce restrict_public_buckets"
  }
}
