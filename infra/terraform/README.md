# Portfolio AWS Infrastructure (Terraform)

This directory contains the complete **Infrastructure as Code (IaC)** definition for provisioning the Frankfurt (`eu-central-1`) production topology defined in [`docs/aws-production-deployment-plan.md`](../../docs/aws-production-deployment-plan.md).

## Provisioned Architecture

1. **Network (`network.tf`)**:
   - VPC (`10.0.0.0/16`), Internet Gateway, Public Subnet (`10.0.1.0/24`), Private Subnet (`10.0.2.0/24`).
   - Public Route Table (`0.0.0.0/0 -> Internet Gateway`).
   - Private Route Table (`0.0.0.0/0 -> Public Edge Linux NAT ENI`), saving `~$32.85/month` compared to a Managed AWS NAT Gateway.
2. **Security Groups (`security.tf`)**:
   - `public-sg`: Allows HTTP (`80`), HTTPS (`443`), SSH (`22`), Prometheus `node_exporter` scraping (`9100`) from the Private Subnet, and NAT traffic from the VPC (`10.0.0.0/16`).
   - `private-sg`: Strictly allows ports `80` (Frontend), `8000` (Backend), `3000` (Central Grafana Hub), and `22` (SSH ProxyJump / DBeaver Tunnel) **only** from `public-sg`.
3. **IAM, CloudWatch & AWS SNS (`iam.tf`)**:
   - Least-privilege EC2 Instance Profile granting `s3:GetObject`, `s3:PutObject`, `s3:DeleteObject`, `s3:ListBucket` on the media bucket, `sns:Publish` on the deployment alerts topic, and `CloudWatchAgentServerPolicy`.
   - AWS SNS Topic (`portfolio-deploy-alerts`) + optional Email subscription (`var.alert_email`) for host disk alerts and Admin Agent alerts. Deployment results are posted to Slack by the `notify-slack` job of the pipeline, not to this topic.
   - CloudWatch Log Group (`/portfolio/production`, 14-day retention).
4. **Compute (`compute.tf`)**:
   - **Public Edge Node (`t4g.nano`, Amazon Linux 2023 ARM64)**: Attached Elastic IP, `source_dest_check = false`, automated `user_data` configuring IPv4 forwarding, `iptables-services` NAT Masquerade, Nginx, Certbot, and Prometheus `node_exporter` (`:9100`).
   - **Private Core Node (`t3.small`, Amazon Linux 2023 x86_64, 25 GB `gp3`)**: Automated `user_data` configuring a 2 GB `/swapfile` (via `dd`), installing Docker Engine + Docker Compose v2 & Buildx CLI plugins, preparing `/opt/Portfolio` and `/opt/monitoring`, and creating the shared `monitoring_net` Docker network.
5. **Media Storage & Global CDN (`storage_cdn.tf`)**:
   - Private S3 Bucket (`PublicAccessBlock` enabled).
   - CloudFront Distribution (`PriceClass_All` covering Europe, North America, and Asia-Pacific Edge POPs) with Origin Access Control (`SigV4`) and `CachingOptimized` policy.

---

## Step-by-Step Deployment Guide

### Step 1: Install Prerequisites (`aws` CLI & `terraform`)
```bash
brew install awscli terraform
aws configure
# Enter your AWS Access Key ID, Secret Access Key, and default region: eu-central-1
```

### Step 2: Prepare Your SSH Key & `terraform.tfvars`
```bash
cd infra/terraform
cp terraform.tfvars.example terraform.tfvars
```
Edit `terraform.tfvars` (gitignored) and provide your SSH public key, custom domain (`lbapps.dev`), and optional `alert_email`.

### Step 3: Initialize, Validate, and Run Tests
```bash
terraform init
terraform validate
terraform test -filter="tests/unit.tftest.hcl"
terraform plan
```

### Step 4: Apply Infrastructure to AWS
```bash
terraform apply
```
Terraform will output:
- `cdn_base_url`
- `dbeaver_ssh_tunnel_summary`
- `private_core_internal_ip`
- `public_edge_elastic_ip`
- `s3_media_bucket_name`
- `sns_deploy_alerts_topic_arn`
- `ssh_proxyjump_command`

### Step 5: Wire Terraform Outputs into DNS, `/opt/Portfolio/.env`, and GitHub Actions
1. **Custom `.dev` DNS (`lbapps.dev`)**: Point `A` records (`@`, `*`) to `public_edge_elastic_ip` and `CNAME` (`cdn`) to `cloudfront_cdn_domain`, then run `sudo certbot --nginx -d portfolio.lbapps.dev -d lbapps.dev -d www.lbapps.dev -d grafana.lbapps.dev` on the Public Edge EC2.
2. **Private Core `/opt/Portfolio/.env`**: SSH into the Private Core EC2 (`terraform output -raw ssh_proxyjump_command`), clone the repo into `/opt/Portfolio`, and set in `/opt/Portfolio/.env`:
   ```dotenv
   MEDIA_STORAGE_MODE=s3
   USE_S3_MEDIA=true
   S3_BUCKET_NAME=<s3_media_bucket_name>
   AWS_REGION=eu-central-1
   S3_ENDPOINT_URL=
   CDN_BASE_URL=https://cdn.lbapps.dev
   GRAFANA_PUBLIC_URL=https://grafana.lbapps.dev
   ```
3. **GitHub Actions Secrets**: Add `BASTION_HOST` (`public_edge_elastic_ip`), `PRIVATE_HOST` (`private_core_internal_ip`), and `SSH_PRIVATE_KEY` to your GitHub repository **Secrets** tab.
