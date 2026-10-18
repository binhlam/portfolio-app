# Technical Specification: Production AWS Deployment for Portfolio & Central Monitoring

- **Version**: 1.0 (Master Blueprint)
- **Target AWS Region**: `eu-central-1` (Europe — Frankfurt, Germany)
- **Estimated Implementation Timeline**: 2 Days (9 Sequential Phases)
- **Estimated Monthly Operating Cost**: **~$25.44 / month**

---

## Table of Contents

1. [Architecture Overview & Monthly Cost Estimate](#1-architecture-overview--monthly-cost-estimate)
2. [Phase 1: Local Codebase Preparation & Enhancements](#2-phase-1-local-codebase-preparation--enhancements)
3. [Phase 2: AWS VPC Network Infrastructure (Public & Private Subnets)](#3-phase-2-aws-vpc-network-infrastructure-public--private-subnets)
4. [Phase 3: Public Edge Instance Setup (`t4g.nano` — NAT Instance, Bastion & Nginx Edge)](#4-phase-3-public-edge-instance-setup-t4gnano--nat-instance-bastion--nginx-edge)
5. [Phase 4: Private Core Instance Setup (`t3.small` — Core App, DB & Central Monitoring)](#5-phase-4-private-core-instance-setup-t3small--core-app-db--central-monitoring)
6. [Phase 5: Central Monitoring Hub Deployment (`grafana.yourdomain.dev`)](#6-phase-5-central-monitoring-hub-deployment-grafanayourdomaindev)
7. [Phase 6: Portfolio Service Deployment, PostgreSQL Dump/Restore & DBeaver Setup](#7-phase-6-portfolio-service-deployment-postgresql-dumprestore--dbeaver-setup)
8. [Phase 7: AWS S3 & Global CloudFront CDN Setup](#8-phase-7-aws-s3--global-cloudfront-cdn-setup)
9. [Phase 8: Custom `.dev` Domain DNS & SSL Certificates (Certbot)](#9-phase-8-custom-dev-domain-dns--ssl-certificates-certbot)
10. [Phase 9: Automated CI/CD with GitHub Actions](#10-phase-9-automated-cicd-with-github-actions)
11. [2-Day Implementation Schedule (Checklist)](#11-2-day-implementation-schedule-checklist)

---

## 1. Architecture Overview & Monthly Cost Estimate

### 1.1. Master Architecture Diagrams

#### A. VPC Network Topology, Edge Gateway & Outbound Flows (`eu-central-1`)

```mermaid
%%{init: {'themeVariables': {'fontSize': '16px'}, 'flowchart': {'nodeSpacing': 35, 'rankSpacing': 45}}}%%
flowchart LR
    Visitor["Global Visitors\n(Browser)"]
    IGW["AWS Internet\nGateway"]

    subgraph VPC["AWS VPC (10.0.0.0/16) — Frankfurt"]
        subgraph Pub["Public Subnet (10.0.1.0/24)"]
            Bastion["EC2 Public: t4g.nano\n(10.0.1.10)\n• Nginx SSL Proxy\n• Linux NAT Instance\n• SSH Bastion (:22)"]
        end

        subgraph Priv["Private Subnet (10.0.2.0/24)"]
            Core["EC2 Private: t3.small\n(10.0.2.20)\n• Portfolio Stack\n• PostgreSQL 16\n• Monitoring Hub"]
        end
    end

    Gemini["Google Gemini API\n& Google OAuth"]
    CW["AWS CloudWatch\nLogs"]

    Visitor -->|"HTTPS :443"| IGW --> Bastion
    Bastion -->|"HTTP Proxy\n10.0.2.20"| Core
    Core -->|"Outbound via NAT"| Bastion --> IGW --> Gemini
    Core -.->|"awslogs driver"| CW
```

#### B. Global Media Delivery (CloudFront CDN + Private S3 OAC)

```mermaid
%%{init: {'themeVariables': {'fontSize': '16px'}, 'flowchart': {'nodeSpacing': 40, 'rankSpacing': 50}}}%%
flowchart LR
    Reader["Global Reader\n(Asia / EU / US)"]
    CF["Amazon CloudFront CDN\n(cdn.yourdomain.dev)\n< 20ms Edge Cache"]
    S3[("Amazon S3 Bucket\n(Private - OAC Only)\nArticle Images")]
    S3EP["S3 Gateway\nVPC Endpoint\n(Free Internal Route)"]
    Backend["Portfolio FastAPI\nAdmin Upload\n(10.0.2.20)"]

    Reader -->|"1. Load Article Image"| CF
    CF -->|"2. Origin Access Control"| S3
    Backend -->|"3. Admin Uploads Image"| S3EP --> S3
```

#### C. Central Monitoring Hub (`grafana.yourdomain.dev`), DBeaver Tunnel & CI/CD

```mermaid
%%{init: {'themeVariables': {'fontSize': '16px'}, 'flowchart': {'nodeSpacing': 35, 'rankSpacing': 45}}}%%
flowchart LR
    subgraph AdminAccess["Admin & Automation"]
        Admin["Admin Mac\n(Browser & DBeaver)"]
        GHA["GitHub Actions\nCI/CD"]
    end

    Bastion["Public Bastion\nt4g.nano (10.0.1.10)\n• Nginx Proxy\n• SSH Bastion (:22)"]

    subgraph PrivateServer["Private Core Server: t3.small (10.0.2.20)"]
        subgraph MonHub["Central Monitoring (/opt/monitoring)"]
            Graf["Grafana Portal\n(:3000)"]
            Prom["Prometheus\n(:9090)"]
            NodeExp["node-exporter\n(:9100)"]
        end

        subgraph AppStack["Portfolio Stack (~/Portfolio)"]
            API["FastAPI Backend\n(/metrics)"]
            DB[("PostgreSQL 16\n(:5432)")]
        end
    end

    Admin -->|"https://grafana.yourdomain.dev"| Bastion --> Graf
    Admin -->|"SSH Tunnel -> :5432"| Bastion -.-> DB
    GHA -->|"SSH ProxyJump Deploy"| Bastion -.-> AppStack
    Graf --> Prom
    Prom -->|"Scrape Metrics"| API & DB & NodeExp
```

#### D. Application Container & Clean Architecture Overview

![Portfolio High-Level Architecture](architecture/portfolio-high-level.png)

### 1.2. Monthly Cost Breakdown (Frankfurt `eu-central-1`)

| Component | Configuration Details | Monthly Cost (USD) | Notes |
| :--- | :--- | :--- | :--- |
| **EC2 Private (`t3.small`)** | 2 vCPU, 2 GiB RAM, running 24/7 | **$15.20** | Hosts Portfolio Stack + Central Monitoring Hub |
| **EC2 Public (`t4g.nano`)** | 2 vCPU ARM, 0.5 GiB RAM, running 24/7 | **$3.30** | Hosts Nginx SSL + Linux NAT + SSH Bastion |
| **Public IPv4 Address** | 1 Elastic IP attached to `t4g.nano` | **$3.65** | `$0.005/hr` (Private EC2 has no public IP, costing $0) |
| **EBS Storage (`gp3` SSD)** | 25 GB (`t3.small`) + 8 GB (`t4g.nano`) = 33 GB | **$3.17** | `$0.096/GB/month` in Frankfurt |
| **Amazon S3** | ~5 GB for article images & DB backups | **$0.12** | S3 Standard (`$0.0245/GB`) + Free S3 VPC Endpoint |
| **Amazon CloudFront CDN** | Global image delivery (< 1 TB / month) | **$0.00** | Covered by AWS *Always Free* tier (1 TB + 10M requests/mo) |
| **Amazon CloudWatch Logs** | Container log streaming (< 5 GB / month) | **$0.00** | Covered by AWS *Always Free* tier (5 GB/mo, 14-day retention) |
| **SSL & CI/CD** | Let's Encrypt + AWS ACM + GitHub Actions | **$0.00** | 100% Free |
| **TOTAL** | **Complete Production Architecture** | **~$25.44 / month** | Saves ~$56/month compared to AWS Managed NAT Gateway + ALB |

---

## 2. Phase 1: Local Codebase Preparation & Enhancements

Complete the following 5 updates in your local repository before provisioning AWS infrastructure:

### Step 1.1: Remove Hardcoded Fallback Secrets & Add AI Chat Rate Limiting

1. **In `docker-compose.yml`**:
   Remove hardcoded fallback credentials and API keys so secrets are never exposed in Git:
   ```yaml
   environment:
     - DATABASE_URL=${DATABASE_URL}
     - GEMINI_API_KEY=${GEMINI_API_KEY}
     - GEMINI_MODELS=${GEMINI_MODELS:-gemini-3.6-flash,gemini-3.7-flash,gemini-3.8-flash,gemini-flash-lite-latest}
     - MODEL_TIMEOUT_SECONDS=${MODEL_TIMEOUT_SECONDS:-60}
     - GOOGLE_CLIENT_ID=${GOOGLE_CLIENT_ID}
   ```

2. **In `frontend/nginx.conf`**:
   Add rate limiting (`limit_req_zone`) on `/api/chat` to prevent bots from spamming requests and exhausting your Gemini API quota:
   ```nginx
   # Place at the top of frontend/nginx.conf (outside the server block)
   limit_req_zone $binary_remote_addr zone=chat_limit:10m rate=6r/m;

   server {
       listen 80;
       server_name localhost;

       # Rate-limit the AI chat endpoint: max 6 requests/minute/IP (with burst of 3)
       location = /api/chat {
           limit_req zone=chat_limit burst=3 nodelay;
           limit_req_status 429;
           proxy_pass http://backend:8000;
           proxy_http_version 1.1;
           proxy_set_header Host $host;
           proxy_set_header X-Real-IP $remote_addr;
           proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
           proxy_set_header X-Forwarded-Proto $scheme;
       }
       # Keep existing /api/, /diagrams/, /mcp/, and / locations below...
   ```

### Step 1.2: Integrate Prometheus Metrics into FastAPI Backend

1. Add dependencies to `backend/pyproject.toml` and `backend/requirements.txt`:
   - `prometheus-fastapi-instrumentator>=7.0.0`
   - `boto3>=1.35.0` (for S3 media uploads)
2. In `backend/app/main.py`, attach the instrumentator to expose `/metrics`:
   ```python
   from prometheus_fastapi_instrumentator import Instrumentator

   # After initializing app = FastAPI(...)
   Instrumentator().instrument(app).expose(app, endpoint="/metrics", include_in_schema=False)
   ```

### Step 1.3: Add S3/CDN Image Upload API & Grafana Redirect Endpoint in Backend

1. **Additional configuration settings in `backend/app/config.py`**:
   - `S3_BUCKET_NAME`: Target S3 bucket name (e.g., `portfolio-media-prod`)
   - `AWS_REGION`: `eu-central-1`
   - `CDN_BASE_URL`: `https://cdn.yourdomain.dev`
   - `GRAFANA_PUBLIC_URL`: `https://grafana.yourdomain.dev`
2. **New Admin HTTP Endpoints (`backend/app/adapters/inbound/http/`)**:
   - `POST /api/admin/media/upload`: Validates Admin session, accepts image files (`png`, `jpg`, `webp`, `svg`), uploads to `S3_BUCKET_NAME` via `boto3.client("s3").upload_fileobj(...)` under `articles/<uuid>-<filename>`, and returns `{"url": "https://cdn.yourdomain.dev/articles/<uuid>-<filename>"}`.
   - `GET /api/admin/monitoring`: Validates Admin session and returns `{"grafana_url": settings.grafana_public_url}`.

### Step 1.4: Update React Admin Portal UI (`frontend`)

1. Add a **"System Monitoring (Grafana)"** button to the Admin header bar that fetches `/api/admin/monitoring` and opens `https://grafana.yourdomain.dev` in a new tab.
2. Add an **"Upload Image to CDN"** button inside the Admin article editor that uploads an image to `/api/admin/media/upload` and copies the resulting Markdown snippet `![alt](https://cdn.yourdomain.dev/...)` for immediate use.

### Step 1.5: Create `docker-compose.prod.yml` for the Portfolio Stack

Create `docker-compose.prod.yml` in the project root:

```yaml
services:
  db:
    image: postgres:16-alpine
    container_name: portfolio-db
    restart: always
    environment:
      POSTGRES_DB: portfolio
      POSTGRES_USER: portfolio_owner
      POSTGRES_PASSWORD: ${DB_PASSWORD}
    ports:
      - "127.0.0.1:5432:5432"
      - "10.0.2.20:5432:5432" # Allows DBeaver SSH Tunnel connections via internal VPC IP only
    volumes:
      - pgdata:/var/lib/postgresql/data
    networks:
      - portfolio_internal
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U portfolio_owner -d portfolio"]
      interval: 10s
      timeout: 5s
      retries: 5
    logging:
      driver: awslogs
      options:
        awslogs-region: eu-central-1
        awslogs-group: /portfolio/production
        awslogs-stream: postgres-db
        awslogs-create-group: "true"

  postgres-exporter:
    image: prometheuscommunity/postgres-exporter:v0.15.0
    container_name: portfolio-pg-exporter
    restart: always
    environment:
      DATA_SOURCE_NAME: "postgresql://portfolio_owner:${DB_PASSWORD}@db:5432/portfolio?sslmode=disable"
    depends_on:
      db:
        condition: service_healthy
    networks:
      - portfolio_internal
      - monitoring_net

  backend:
    build:
      context: ./backend
    container_name: portfolio-backend
    restart: always
    environment:
      - DATABASE_URL=postgresql+psycopg://portfolio_owner:${DB_PASSWORD}@db:5432/portfolio
      - GEMINI_API_KEY=${GEMINI_API_KEY}
      - GEMINI_MODELS=${GEMINI_MODELS:-gemini-3.6-flash,gemini-3.8-flash}
      - MODEL_TIMEOUT_SECONDS=${MODEL_TIMEOUT_SECONDS:-60}
      - GOOGLE_CLIENT_ID=${GOOGLE_CLIENT_ID}
      - S3_BUCKET_NAME=${S3_BUCKET_NAME}
      - AWS_REGION=${AWS_REGION:-eu-central-1}
      - CDN_BASE_URL=${CDN_BASE_URL}
      - GRAFANA_PUBLIC_URL=${GRAFANA_PUBLIC_URL:-https://grafana.yourdomain.dev}
    depends_on:
      db:
        condition: service_healthy
    networks:
      - portfolio_internal
      - portfolio_web
      - monitoring_net
    logging:
      driver: awslogs
      options:
        awslogs-region: eu-central-1
        awslogs-group: /portfolio/production
        awslogs-stream: fastapi-backend
        awslogs-create-group: "true"

  frontend:
    build:
      context: ./frontend
      args:
        - VITE_GOOGLE_CLIENT_ID=${GOOGLE_CLIENT_ID}
    container_name: portfolio-frontend
    restart: always
    ports:
      - "80:80"
    depends_on:
      - backend
    networks:
      - portfolio_web
    logging:
      driver: awslogs
      options:
        awslogs-region: eu-central-1
        awslogs-group: /portfolio/production
        awslogs-stream: nginx-frontend
        awslogs-create-group: "true"

volumes:
  pgdata:

networks:
  portfolio_web:
    driver: bridge
  portfolio_internal:
    driver: bridge
    internal: true
  monitoring_net:
    external: true
```

---

## 3. Phase 2: AWS VPC Network Infrastructure (Public & Private Subnets)

Log into the AWS Management Console and select **Europe (Frankfurt) `eu-central-1`**.

### Step 2.1: Create VPC, Subnets & Internet Gateway
1. Go to **VPC Dashboard** $\rightarrow$ **Create VPC** $\rightarrow$ Select **VPC and more**:
   - **Name tag**: `portfolio`
   - **IPv4 CIDR block**: `10.0.0.0/16`
   - **Number of Availability Zones (AZs)**: `1` (`eu-central-1a` to avoid cross-AZ data transfer fees).
   - **Number of public subnets**: `1` (CIDR: `10.0.1.0/24`)
   - **Number of private subnets**: `1` (CIDR: `10.0.2.0/24`)
   - **NAT gateways**: Select **`None`** *(Do not provision an AWS Managed NAT Gateway to avoid the $38/mo charge)*.
   - **VPC endpoints**: Select **`S3 Gateway`** *(100% Free; automatically attaches to your route tables so the private instance accesses S3 directly over the AWS internal network)*.
   - Click **Create VPC**.

### Step 2.2: Configure Security Groups

#### 1. `SG-Public-Edge` (For the `t4g.nano` instance in the Public Subnet)
- **Inbound Rules**:
  | Type | Port | Source | Purpose |
  | :--- | :--- | :--- | :--- |
  | `SSH` | `22` | `0.0.0.0/0` | Allows SSH access (for your Mac / DBeaver and GitHub Actions) using `.pem` key |
  | `HTTP` | `80` | `0.0.0.0/0` | Public web traffic & Let's Encrypt ACME HTTP-01 challenge |
  | `HTTPS` | `443` | `0.0.0.0/0` | HTTPS traffic for `yourdomain.dev` and `grafana.yourdomain.dev` |
  | `All traffic` | `All` | `10.0.2.0/24` | Accepts outbound traffic from the Private Subnet for NAT routing |
- **Outbound Rules**: `All traffic` $\rightarrow$ `0.0.0.0/0`.

#### 2. `SG-Private-Core` (For the `t3.small` instance in the Private Subnet)
- **Inbound Rules**:
  | Type | Port | Source | Purpose |
  | :--- | :--- | :--- | :--- |
  | `SSH` | `22` | `SG-Public-Edge` | Allows SSH ProxyJump only from the Public Bastion |
  | `HTTP` | `80` | `SG-Public-Edge` | Allows Public Nginx to reverse-proxy to `portfolio-frontend` |
  | `Custom TCP` | `3000` | `SG-Public-Edge` | Allows Public Nginx to reverse-proxy to `Grafana Portal` |
  | `PostgreSQL` | `5432` | `SG-Public-Edge` | Allows DBeaver SSH Tunnel connections from the Public Bastion |
- **Outbound Rules**: `All traffic` $\rightarrow$ `0.0.0.0/0` *(routed via the Private Route Table to the NAT instance)*.

### Step 2.3: Create IAM Role for the Private Instance (`PortfolioPrivateEC2Role`)
1. Go to **IAM** $\rightarrow$ **Roles** $\rightarrow$ **Create role** $\rightarrow$ Select **AWS service (EC2)**.
2. Attach 2 policies:
   - `CloudWatchAgentServerPolicy` (enables Docker `awslogs` to create log groups/streams and push logs).
   - `AmazonS3FullAccess` (or a scoped policy granting `s3:PutObject`, `s3:GetObject`, `s3:DeleteObject` on `arn:aws:s3:::portfolio-media-prod/*`).
3. Role name: `PortfolioPrivateEC2Role`.

---

## 4. Phase 3: Public Edge Instance Setup (`t4g.nano` — NAT Instance, Bastion & Nginx Edge)

### Step 3.1: Launch EC2 `t4g.nano` & Associate Elastic IP
1. **EC2 Dashboard** $\rightarrow$ **Launch instance**:
   - **Name**: `edge-gateway-public`
   - **AMI**: `Amazon Linux 2023 AMI` (**Architecture: `64-bit (Arm)`** for Graviton `t4g` instances).
   - **Instance type**: `t4g.nano` (2 vCPU, 0.5 GiB RAM — $3.30/month).
   - **Key pair**: Create/select `portfolio-key.pem` (save to `~/.ssh/portfolio-key.pem` on your Mac and run `chmod 400 ~/.ssh/portfolio-key.pem`).
   - **Network settings**:
     - **VPC**: `portfolio-vpc`
     - **Subnet**: `portfolio-subnet-public1` (`10.0.1.0/24`)
     - **Auto-assign public IP**: `Enable`
     - **Primary IP (Private IP)**: Set explicitly to `10.0.1.10` (under *Advanced network configuration*, or let AWS auto-assign).
     - **Security group**: Select `SG-Public-Edge`.
   - **Storage**: `8 GiB gp3`.
2. **Associate Elastic IP**:
   - Go to **Elastic IPs** $\rightarrow$ **Allocate Elastic IP address** $\rightarrow$ **Associate** with `edge-gateway-public`. Note this address as `<PUBLIC_EIP>`.

### Step 3.2: Disable Source/Destination Check & Update Private Route Table
1. **Disable Source/Destination Check**:
   - Select `edge-gateway-public` $\rightarrow$ **Actions** $\rightarrow$ **Networking** $\rightarrow$ **Change source/destination check** $\rightarrow$ Check **Stop** $\rightarrow$ **Save**.
2. **Route Private Subnet Outbound Traffic to Public Instance**:
   - Go to **VPC** $\rightarrow$ **Route Tables** $\rightarrow$ Select the Route Table for **Private Subnet (`10.0.2.0/24`)**.
   - **Routes** tab $\rightarrow$ **Edit routes** $\rightarrow$ **Add route**:
     - **Destination**: `0.0.0.0/0`
     - **Target**: Select **Network Interface** $\rightarrow$ Choose the `eni-xxxx` of `edge-gateway-public`.
   - Click **Save changes**.

### Step 3.3: Enable Linux NAT Masquerade & Install Nginx on Public Instance (Amazon Linux 2023)
SSH into the Public instance:
```bash
ssh -i ~/.ssh/portfolio-key.pem ec2-user@<PUBLIC_EIP>
```
Run the setup commands for NAT routing, Nginx, and Certbot on **Amazon Linux 2023**:
```bash
sudo dnf update -y

# 1. Enable IPv4 forwarding in the Linux kernel
echo "net.ipv4.ip_forward = 1" | sudo tee /etc/sysctl.d/99-nat.conf
sudo sysctl --system

# 2. Detect primary network interface (typically ens5 or enX0 on t4g)
NET_IFACE=$(ip route show default | awk '/default/ {print $5; exit}')
echo "Primary network interface: $NET_IFACE"

# 3. Install iptables-services & configure NAT Masquerade for the 10.0.0.0/16 VPC CIDR
sudo dnf install -y iptables-services
sudo iptables -t nat -A POSTROUTING -o "$NET_IFACE" -s 10.0.0.0/16 -j MASQUERADE
sudo iptables -F FORWARD

# 4. Persist iptables rules across reboots on Amazon Linux 2023
sudo service iptables save
sudo systemctl enable --now iptables

# 5. Install Nginx and Certbot
sudo dnf install -y nginx certbot python3-certbot-nginx
sudo systemctl enable --now nginx
```

---

## 5. Phase 4: Private Core Instance Setup (`t3.small` — Core App, DB & Central Monitoring)

### Step 4.1: Launch EC2 `t3.small` in the Private Subnet
1. **EC2 Dashboard** $\rightarrow$ **Launch instance**:
   - **Name**: `core-server-private`
   - **AMI**: `Amazon Linux 2023 AMI` (**Architecture: `64-bit (x86)`**).
   - **Instance type**: `t3.small` (2 vCPU, 2 GiB RAM).
   - **Key pair**: Select `portfolio-key.pem`.
   - **Network settings**:
     - **VPC**: `portfolio-vpc`
     - **Subnet**: `portfolio-subnet-private1` (`10.0.2.0/24`)
     - **Auto-assign public IP**: `Disable` *(Strictly no public IP)*.
     - **Primary IP (Private IP)**: Set explicitly to `10.0.2.20` (or let AWS auto-assign).
     - **Security group**: Select `SG-Private-Core`.
   - **Advanced details** $\rightarrow$ **IAM instance profile**: Select **`PortfolioPrivateEC2Role`** (`portfolio-private-ec2-role-prod`).
   - **Storage**: `25 GiB gp3` (or `20 GiB gp3`).

### Step 4.2: Configure SSH `ProxyJump` on Your Mac
Add the following entries to `~/.ssh/config` on your Mac to connect directly to the Private instance with a single command:
```ssh-config
Host portfolio-bastion
    HostName <PUBLIC_EIP>
    User ec2-user
    IdentityFile ~/.ssh/portfolio-key.pem

Host portfolio-private
    HostName 10.0.2.20
    User ec2-user
    IdentityFile ~/.ssh/portfolio-key.pem
    ProxyJump portfolio-bastion
```
Connect from your Mac terminal:
```bash
ssh portfolio-private
```
Verify outbound internet connectivity via the NAT instance:
```bash
curl -I https://generativelanguage.googleapis.com
```
*(An HTTP response from Google confirms that NAT routing from the Private Subnet to the Gemini API is working).*

### Step 4.3: Configure 2GB Swap, Install Docker & Create `monitoring_net` (Amazon Linux 2023)
On `portfolio-private` (`10.0.2.20`), run:
```bash
sudo dnf update -y
sudo dnf install -y git wget tar docker

# 1. Create a 2GB Swap file (using dd for Amazon Linux 2023 XFS root filesystem)
sudo dd if=/dev/zero of=/swapfile bs=128M count=16 status=progress
sudo chmod 600 /swapfile
sudo mkswap /swapfile
sudo swapon /swapfile
echo '/swapfile swap swap defaults 0 0' | sudo tee -a /etc/fstab

# 2. Enable Docker Engine & Install Docker Compose v2 + Buildx CLI Plugins
sudo systemctl enable --now docker
sudo usermod -aG docker ec2-user

sudo mkdir -p /usr/local/lib/docker/cli-plugins
sudo curl -SL "https://github.com/docker/compose/releases/latest/download/docker-compose-linux-$(uname -m)" \
  -o /usr/local/lib/docker/cli-plugins/docker-compose
sudo chmod +x /usr/local/lib/docker/cli-plugins/docker-compose

BUILDX_VERSION=$(curl -s https://api.github.com/repos/docker/buildx/releases/latest | grep '"tag_name":' | sed -E 's/.*"([^"]+)".*/\1/')
sudo curl -SL "https://github.com/docker/buildx/releases/download/${BUILDX_VERSION}/buildx-${BUILDX_VERSION}.linux-amd64" \
  -o /usr/local/lib/docker/cli-plugins/docker-buildx
sudo chmod +x /usr/local/lib/docker/cli-plugins/docker-buildx

newgrp docker

# 3. Create shared external Docker network for Central Monitoring and all services
docker network create monitoring_net
```

---

## 6. Phase 5: Central Monitoring Hub Deployment (`grafana.yourdomain.dev`)

On the Private instance (`10.0.2.20`), create a dedicated `/opt/monitoring` stack decoupled from individual application repositories:

```bash
sudo mkdir -p /opt/monitoring
sudo chown -R ec2-user:ec2-user /opt/monitoring
cd /opt/monitoring
```

### Step 5.1: Create `/opt/monitoring/prometheus.yml`
```yaml
global:
  scrape_interval: 15s
  evaluation_interval: 15s

scrape_configs:
  # 1. Prometheus self-monitoring
  - job_name: "prometheus"
    static_configs:
      - targets: ["localhost:9090"]

  # 2. Infrastructure metrics (CPU, RAM, Disk, Network) for Private Core EC2
  - job_name: "ec2-nodes"
    static_configs:
      - targets: ["node-exporter:9100"]
        labels:
          instance_name: "core-server-private (t3.small)"

  # 3. Portfolio FastAPI Backend (HTTP Traffic, Latency, AI Chat Metrics)
  - job_name: "portfolio-backend"
    metrics_path: "/metrics"
    static_configs:
      - targets: ["portfolio-backend:8000"]

  # 4. Portfolio PostgreSQL Database Metrics
  - job_name: "portfolio-postgres"
    static_configs:
      - targets: ["portfolio-pg-exporter:9187"]
```

### Step 5.2: Create `/opt/monitoring/docker-compose.yml` & Launch
```yaml
services:
  prometheus:
    image: prom/prometheus:v2.54.1
    container_name: central-prometheus
    restart: always
    command:
      - "--config.file=/etc/prometheus/prometheus.yml"
      - "--storage.tsdb.path=/prometheus"
      - "--storage.tsdb.retention.time=15d"
    volumes:
      - ./prometheus.yml:/etc/prometheus/prometheus.yml:ro
      - prometheus_data:/prometheus
    networks:
      - monitoring_net

  node-exporter:
    image: prom/node-exporter:v1.8.2
    container_name: private-node-exporter
    restart: always
    pid: "host"
    command:
      - "--path.rootfs=/host"
    volumes:
      - "/:/host:ro,rslave"
    networks:
      - monitoring_net

  grafana:
    image: grafana/grafana:11.2.0
    container_name: central-grafana
    restart: always
    ports:
      - "3000:3000"
    environment:
      - GF_SERVER_ROOT_URL=https://grafana.yourdomain.dev
      - GF_SERVER_DOMAIN=grafana.yourdomain.dev
      - GF_SECURITY_ADMIN_USER=${GRAFANA_ADMIN_USER:-admin}
      - GF_SECURITY_ADMIN_PASSWORD=${GRAFANA_ADMIN_PASSWORD}
      - GF_USERS_ALLOW_SIGN_UP=false
    volumes:
      - grafana_data:/var/lib/grafana
    depends_on:
      - prometheus
    networks:
      - monitoring_net

volumes:
  prometheus_data:
  grafana_data:

networks:
  monitoring_net:
    external: true
```
Start the Central Monitoring Hub:
```bash
echo "GRAFANA_ADMIN_PASSWORD=YOUR_STRONG_GRAFANA_PASSWORD" > /opt/monitoring/.env
chmod 600 /opt/monitoring/.env
docker compose up -d
```

---

## 7. Phase 6: Portfolio Service Deployment, PostgreSQL Dump/Restore & DBeaver Setup

### Step 6.1: Clone Repository & Launch Portfolio Stack on Private Instance (`10.0.2.20`)
```bash
cd ~
git clone git@github.com:binhlam/Portfolio.git
cd Portfolio

cat << 'EOF' > .env
DB_PASSWORD=YOUR_STRONG_DB_PASSWORD
GEMINI_API_KEY=YOUR_ACTUAL_GEMINI_API_KEY
GEMINI_MODELS=gemini-3.6-flash,gemini-3.8-flash
MODEL_TIMEOUT_SECONDS=60
GOOGLE_CLIENT_ID=510355737200-n7stj4m3qc55fuvclkc961doshdp0v20.apps.googleusercontent.com
S3_BUCKET_NAME=portfolio-media-prod
AWS_REGION=eu-central-1
CDN_BASE_URL=https://cdn.yourdomain.dev
GRAFANA_PUBLIC_URL=https://grafana.yourdomain.dev
EOF
chmod 600 .env

docker compose -f docker-compose.prod.yml up -d --build
```

### Step 6.2: Dump Local PostgreSQL Database & Restore to Private Server
Run on your **local Mac**:
```bash
# 1. Export your local PostgreSQL database to an SQL dump file (using Mac superuser 'binhlam')
pg_dump -h localhost -U binhlam -d portfolio \
  --clean --if-exists --no-owner --no-privileges \
  -f portfolio_backup.sql

# 2. Copy the dump file through the Bastion directly to the Private instance
scp portfolio_backup.sql portfolio-app:~/

# 3. Restore into the PostgreSQL container on the Private instance
ssh portfolio-app "docker compose -f /opt/Portfolio/docker-compose.prod.yml exec -T db psql -U portfolio_owner -d portfolio < ~/portfolio_backup.sql && rm ~/portfolio_backup.sql"
```

### Step 6.3: Connect DBeaver on Your Mac to PostgreSQL in the Private Subnet
1. Open **DBeaver** $\rightarrow$ **New Database Connection** $\rightarrow$ Select **PostgreSQL**.
2. Go to the **SSH** tab:
   - Check **Use SSH Tunnel**.
   - **Host/IP**: `<PUBLIC_EIP>` (Public IP of `t4g.nano`) | **Port**: `22`.
   - **User Name**: `ec2-user`.
   - **Authentication Method**: `Public Key` $\rightarrow$ select `~/.ssh/portfolio-key.pem`.
3. Go to the **Main** tab:
   - **Host**: `10.0.2.20` *(Internal VPC IP of `t3.small`)* | **Port**: `5432`.
   - **Database**: `portfolio` | **Username**: `portfolio_owner` | **Password**: `<DB_PASSWORD>`.
4. Click **Test Connection** $\rightarrow$ **Finish**.

---

## 8. Phase 7: AWS S3 & Global CloudFront CDN Setup

### Step 7.1: Create Private S3 Bucket (`eu-central-1`)
1. Go to **S3** $\rightarrow$ **Create bucket**:
   - **Bucket name**: `portfolio-media-prod` (or your globally unique name).
   - **Region**: `eu-central-1`.
   - **Block Public Access**: Keep **Block all public access** checked.
   - Click **Create bucket**.

### Step 7.2: Create CloudFront CDN Distribution
1. *(Optional for custom `cdn.yourdomain.dev` subdomain)*: In **AWS Certificate Manager (ACM)**, switch region to **`us-east-1` (N. Virginia)** (required by CloudFront), click **Request certificate** for `cdn.yourdomain.dev`, and validate via DNS CNAME.
2. Go to **CloudFront** $\rightarrow$ **Create distribution**:
   - **Origin domain**: Select `portfolio-media-prod.s3.eu-central-1.amazonaws.com`.
   - **Origin access**: Select **Origin access control settings (recommended)** $\rightarrow$ Click **Create new OAC** $\rightarrow$ **Create**.
   - **Viewer protocol policy**: `Redirect HTTP to HTTPS`.
   - **Cache policy**: `CachingOptimized`.
   - **Alternate domain name (CNAME)**: `cdn.yourdomain.dev` + Select the ACM SSL certificate.
   - Click **Create distribution**.
3. **Apply S3 Bucket Policy**:
   - Click **Copy policy** from the CloudFront banner, navigate to your S3 Bucket $\rightarrow$ **Permissions** tab $\rightarrow$ **Bucket policy** $\rightarrow$ Paste and **Save**.

---

## 9. Phase 8: Custom `.dev` Domain DNS & SSL Certificates (Certbot)

### Step 8.1: Configure DNS Records on Namecheap (or Registrar)
In your `.dev` domain's **Advanced DNS** panel, configure these 4 records:

| Type | Host | Value | TTL |
| :--- | :--- | :--- | :--- |
| **A Record** | `@` | `<PUBLIC_EIP>` | Automatic |
| **A Record** | `www` | `<PUBLIC_EIP>` | Automatic |
| **A Record** | `grafana` | `<PUBLIC_EIP>` | Automatic |
| **CNAME Record** | `cdn` | `<d123456abcdef.cloudfront.net>` | Automatic |

### Step 8.2: Configure Nginx Reverse Proxy on Public Instance (`t4g.nano` — Amazon Linux 2023)
SSH into the Public instance (`ssh portfolio-bastion`). On Amazon Linux 2023, Nginx loads site configurations directly from `/etc/nginx/conf.d/*.conf`. Create `/etc/nginx/conf.d/portfolio.conf`:

```nginx
# 1. Main Portfolio Application (yourdomain.dev)
server {
    listen 80;
    server_name yourdomain.dev www.yourdomain.dev;
    client_max_body_size 20M; # Allow Admin image uploads up to 20MB

    location / {
        proxy_pass http://10.0.2.20:80;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}

# 2. Central Monitoring Portal (grafana.yourdomain.dev)
server {
    listen 80;
    server_name grafana.yourdomain.dev;

    location / {
        proxy_pass http://10.0.2.20:3000;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```
Validate the configuration, reload Nginx, and provision Let's Encrypt HTTPS certificates via Certbot:
```bash
sudo nginx -t && sudo systemctl reload nginx

# Issue SSL certificates for both the main domain and Grafana subdomain
sudo certbot --nginx -d yourdomain.dev -d www.yourdomain.dev -d grafana.yourdomain.dev
```

### Step 8.3: Configure Grafana Dashboards (`https://grafana.yourdomain.dev`)
1. Open `https://grafana.yourdomain.dev` and sign in as `admin`.
2. Navigate to **Connections** $\rightarrow$ **Data sources** $\rightarrow$ **Add data source** $\rightarrow$ Select **Prometheus**:
   - **Prometheus server URL**: `http://prometheus:9090`
   - Click **Save & test**.
3. Navigate to **Dashboards** $\rightarrow$ **New** $\rightarrow$ **Import** and import these standard dashboards:
   - **`1860`** (*Node Exporter Full*): Visualizes CPU, RAM, Disk, and Network traffic for `core-server-private (t3.small)`.
   - **`9628`** (*PostgreSQL Database*): Visualizes database connections, queries, and cache performance.
   - Create/Import a FastAPI dashboard tracking request rate, p95 latency, and `/api/chat` invocations.

---

## 10. Phase 9: Automated CI/CD with GitHub Actions

### Step 9.1: Configure GitHub Repository Secrets
In your GitHub repository, navigate to **Settings** $\rightarrow$ **Secrets and variables** $\rightarrow$ **Actions** and add 3 Repository Secrets:
1. `SSH_PRIVATE_KEY`: Full contents of `~/.ssh/portfolio-key.pem`.
2. `BASTION_HOST`: `<PUBLIC_EIP>` of your `t4g.nano` instance.
3. `PRIVATE_HOST`: `10.0.2.20` (Private IP of your `t3.small` instance).

### Step 9.2: Update `.github/workflows/deploy.yml`
Replace the placeholder `deploy-to-aws` job in `.github/workflows/deploy.yml` with automated SSH ProxyJump deployment:

```yaml
  deploy-to-aws:
    name: deploy-to-aws
    needs: [frontend-ci, backend-ci]
    if: (github.ref == 'refs/heads/main' || github.ref == 'refs/heads/production') && github.event_name == 'push'
    runs-on: ubuntu-latest
    steps:
      - name: Deploy to Private EC2 via Bastion ProxyJump
        env:
          SSH_PRIVATE_KEY: ${{ secrets.SSH_PRIVATE_KEY }}
          BASTION_HOST: ${{ secrets.BASTION_HOST }}
          PRIVATE_HOST: ${{ secrets.PRIVATE_HOST }}
        run: |
          mkdir -p ~/.ssh
          echo "$SSH_PRIVATE_KEY" > ~/.ssh/id_rsa
          chmod 600 ~/.ssh/id_rsa

          cat <<EOF > ~/.ssh/config
          Host bastion
              HostName $BASTION_HOST
              User ec2-user
              IdentityFile ~/.ssh/id_rsa
              StrictHostKeyChecking no

          Host private-target
              HostName $PRIVATE_HOST
              User ec2-user
              IdentityFile ~/.ssh/id_rsa
              ProxyJump bastion
              StrictHostKeyChecking no
          EOF
          chmod 600 ~/.ssh/config

          ssh private-target << 'ENDSSH'
            set -e
            cd ~/Portfolio
            git pull origin main
            docker compose -f docker-compose.prod.yml up -d --build
            docker compose -f docker-compose.prod.yml exec -T backend alembic upgrade head
            docker image prune -f
          ENDSSH
```

---

## 11. 2-Day Implementation Schedule (Checklist)

### Day 1: Local Codebase Enhancements & Core AWS Infrastructure
- [ ] **Session 1 (Day 1 Morning)**: Complete **Phase 1** locally (Remove fallback secrets in `docker-compose.yml`, add Nginx rate limiting, integrate Prometheus `/metrics`, implement S3 upload API + Grafana redirect button in Admin Portal, create `docker-compose.prod.yml`).
- [ ] **Session 2 (Day 1 Afternoon)**: Complete **Phase 2 & Phase 3** on AWS (Create VPC + Public/Private Subnets + Free S3 Endpoint, launch `t4g.nano`, configure `iptables` NAT Masquerade and Private Route Table).
- [ ] **Session 3 (Day 1 Evening)**: Complete **Phase 4 & Phase 5** (Launch Private `t3.small`, configure SSH `ProxyJump`, set up 2GB Swap + Docker, deploy `/opt/monitoring` Central Monitoring Hub with Prometheus & Grafana).

### Day 2: Database Migration, S3/CDN, `.dev` SSL & CI/CD Automation
- [ ] **Session 4 (Day 2 Morning)**: Complete **Phase 6 & Phase 7** (Deploy `Portfolio` stack on Private EC2, `pg_dump` local database and restore to remote container, verify **DBeaver SSH Tunnel** connection, create S3 Bucket + CloudFront OAC distribution).
- [ ] **Session 5 (Day 2 Afternoon)**: Complete **Phase 8 & Phase 9** (Map `.dev` and `grafana` DNS records, issue HTTPS certificates via Certbot, import Grafana Dashboards `#1860` & `#9628`, configure GitHub Secrets, and verify end-to-end GitHub Actions auto-deployment).
