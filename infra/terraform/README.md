# Portfolio AWS Infrastructure (Terraform)

This directory contains the complete **Infrastructure as Code (IaC)** definition for provisioning the Frankfurt (`eu-central-1`) production topology defined in [`docs/aws-production-deployment-plan.md`](../../docs/aws-production-deployment-plan.md).

## Provisioned Architecture

1. **Network (`network.tf`)**:
   - VPC (`10.0.0.0/16`), Internet Gateway, Public Subnet (`10.0.1.0/24`), Private Subnet (`10.0.2.0/24`).
   - Public Route Table (`0.0.0.0/0 -> Internet Gateway`).
   - Private Route Table (`0.0.0.0/0 -> Public Edge Linux NAT ENI`), saving `~$32.85/month` compared to a Managed AWS NAT Gateway.
2. **Security Groups (`security.tf`)**:
   - `public-sg`: Allows HTTP (`80`), HTTPS (`443`), SSH (`22`), and NAT traffic from the Private Subnet (`10.0.2.0/24`).
   - `private-sg`: Strictly allows ports `80` (Frontend), `8000` (Backend), `3000` (Central Grafana Hub), and `22` (SSH ProxyJump / DBeaver Tunnel) **only** from `public-sg`.
3. **IAM & CloudWatch (`iam.tf`)**:
   - Least-privilege EC2 Instance Profile granting `s3:GetObject`, `s3:PutObject`, `s3:DeleteObject`, `s3:ListBucket` on the media bucket and `CloudWatchAgentServerPolicy`.
   - CloudWatch Log Groups (`/portfolio/prod/backend` and `/portfolio/prod/postgresql`, 14-day retention).
4. **Compute (`compute.tf`)**:
   - **Public Edge Node (`t4g.nano`, Ubuntu 24.04 ARM64)**: Attached Elastic IP, `source_dest_check = false`, automated `user_data` configuring IPv4 forwarding, `iptables MASQUERADE`, Nginx, and Certbot.
   - **Private Core Node (`t3.small`, Ubuntu 24.04 x86_64, 20 GB `gp3`)**: Automated `user_data` configuring a 2 GB `/swapfile` and installing Docker Engine + Docker Compose plugin over the NAT route.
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
Generate a dedicated SSH key pair (if you don't already have one for deployment) and copy the example variables file:
```bash
ssh-keygen -t ed25519 -C "portfolio-aws-prod" -f ~/.ssh/portfolio_aws_ed25519 -N ""
cd infra/terraform
cp terraform.tfvars.example terraform.tfvars
```
Edit `terraform.tfvars` (which is gitignored) and paste the contents of `cat ~/.ssh/portfolio_aws_ed25519.pub` into `ssh_public_key`, along with your actual `.dev` domain name.

### Step 3: Initialize, Validate, and Preview the Plan
```bash
terraform init
terraform validate
terraform plan
```

### Step 4: Apply Infrastructure to AWS
```bash
terraform apply
```
Type `yes` when prompted. Within ~2–3 minutes, Terraform will output:
- `cdn_base_url` (e.g., `https://d12345abcdef.cloudfront.net`)
- `dbeaver_ssh_tunnel_summary`
- `private_core_internal_ip` (e.g., `10.0.2.15`)
- `public_edge_elastic_ip` (e.g., `3.120.x.x`)
- `s3_media_bucket_name` (e.g., `portfolio-media-prod-123456789012`)
- `ssh_proxyjump_command`

### Step 5: Wire Terraform Outputs into DNS, `.env`, and GitHub Actions
1. **Custom `.dev` DNS**: Point `A` records (`@`, `www`, `grafana`) to `public_edge_elastic_ip`, then run `sudo certbot --nginx -d yourdomain.dev -d www.yourdomain.dev -d grafana.yourdomain.dev` on the Public Edge EC2.
2. **Private Core `.env`**: SSH into the Private Core EC2 (`terraform output -raw ssh_proxyjump_command`), clone the repo, and set in `.env`:
   ```env
   MEDIA_STORAGE_MODE=s3
   USE_S3_MEDIA=true
   S3_BUCKET_NAME=<s3_media_bucket_name>
   AWS_REGION=eu-central-1
   CDN_BASE_URL=<cdn_base_url>
   GRAFANA_PUBLIC_URL=https://grafana.yourdomain.dev
   ```
3. **GitHub Actions Secrets**: Add `BASTION_HOST` (`public_edge_elastic_ip`), `PRIVATE_HOST` (`private_core_internal_ip`), and `SSH_PRIVATE_KEY` (`cat ~/.ssh/portfolio_aws_ed25519`) to your GitHub repository secrets.
