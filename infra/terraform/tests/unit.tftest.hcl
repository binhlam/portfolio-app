# -------------------------------------------------------------
# OFFLINE UNIT TEST (Terraform 1.6+)
# Uses mock_provider so tests run in 0.5s without any cloud network
# -------------------------------------------------------------

mock_provider "aws" {
  mock_data "aws_caller_identity" {
    defaults = {
      account_id = "111122223333"
      arn        = "arn:aws:iam::111122223333:root"
    }
  }

  mock_data "aws_availability_zones" {
    defaults = {
      names = ["eu-central-1a", "eu-central-1b", "eu-central-1c"]
    }
  }
}

variables {
  ssh_public_key    = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIGoEXAMPLEPUBLICKEYFORTESTINGPURPOSESONLY user@localhost"
  aws_region        = "eu-central-1"
  project_name      = "portfolio"
  environment       = "prod"
  use_localstack    = false
  enable_cloudfront = true
}

run "verify_cidr_and_routing_contracts" {
  command = plan

  assert {
    condition     = aws_vpc.main.cidr_block == "10.0.0.0/16"
    error_message = "Production VPC CIDR must strictly be 10.0.0.0/16"
  }

  assert {
    condition     = aws_subnet.public.cidr_block == "10.0.1.0/24"
    error_message = "Public subnet CIDR must be 10.0.1.0/24"
  }

  assert {
    condition     = aws_subnet.private.cidr_block == "10.0.2.0/24"
    error_message = "Private subnet CIDR must be 10.0.2.0/24"
  }
}

run "verify_security_hardening" {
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

  assert {
    condition     = aws_sns_topic.deploy_alerts.name == "portfolio-deploy-alerts"
    error_message = "SNS deployment alerts topic must be named portfolio-deploy-alerts"
  }
}
