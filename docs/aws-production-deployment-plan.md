# Technical Specification: Production AWS Deployment for Portfolio & Central Monitoring

> Provider note (2026-12-03): this dated record describes the Google Gemini adapter the project used at the time. That adapter was removed and the application now calls the Claude API; see [decisions](decisions.md). The text below is kept unchanged as a record.

> Runtime configuration update (2026-10-20): [the current runbook](runtime-configuration.md) uses one ignored root `.env`, Compose `env_file` and manual Session Manager access. The earlier custom Apply/Parameter Store automation was removed before AWS activation. Backend has no environment overrides; Python builds its database URL from required root `.env` components. Prepare the existing production file before deploying this revision. Public Google Client ID is read at runtime.

- **Version**: 2.0 (Production As-Built Master Blueprint — Updated for 2026 AWS Console UI)
- **Live Domains**:
  - **Portfolio & MCP App**: `https://portfolio.lbapps.dev` (and `https://lbapps.dev`)
  - **Central Monitoring Hub (Grafana)**: `https://grafana.lbapps.dev`
  - **Global Media CDN (CloudFront + S3)**: `https://cdn.lbapps.dev`
- **Target AWS Region**: `eu-central-1` (Europe — Frankfurt, Germany) *(plus `us-east-1` for CloudFront ACM certificate)*
- **Operating System**: Amazon Linux 2023 (`ARM64` on `t4g.nano`, `x86_64` on `t3.small`)
- **Estimated Monthly Operating Cost**: **~$25.44 / month**

---

## Table of Contents

1. [Architecture Overview & Monthly Cost Estimate](#1-architecture-overview--monthly-cost-estimate)
2. [Phase 1: Local Codebase Preparation & Production Enhancements](#2-phase-1-local-codebase-preparation--production-enhancements)
3. [Phase 2: AWS VPC Network Infrastructure (Public & Private Subnets)](#3-phase-2-aws-vpc-network-infrastructure-public--private-subnets)
4. [Phase 3: Public Edge Instance Setup (`t4g.nano` — NAT Instance, Bastion, Nginx Edge & Node Exporter)](#4-phase-3-public-edge-instance-setup-t4gnano--nat-instance-bastion-nginx-edge--node-exporter)
5. [Phase 4: Private Core Instance Setup (`t3.small` — Core App, DB & Central Monitoring)](#5-phase-4-private-core-instance-setup-t3small--core-app-db--central-monitoring)
6. [Phase 5: Central Monitoring Hub Deployment (`grafana.lbapps.dev`) & `k6` Load Testing](#6-phase-5-central-monitoring-hub-deployment-grafanalbappsdev--k6-load-testing)
7. [Phase 6: Portfolio Service Deployment (`/opt/Portfolio`), PostgreSQL Restore & DBeaver SSH Tunnel](#7-phase-6-portfolio-service-deployment-optportfolio-postgresql-restore--dbeaver-ssh-tunnel)
8. [Phase 7: AWS S3, Global CloudFront CDN (`cdn.lbapps.dev`) & Stateless Media Migration](#8-phase-7-aws-s3-global-cloudfront-cdn-cdnlbappsdev--stateless-media-migration)
9. [Phase 8: Custom `.dev` Domain DNS (Namecheap) & SSL Certificates (Certbot)](#9-phase-8-custom-dev-domain-dns-namecheap--ssl-certificates-certbot)
10. [Phase 9: Automated CI/CD with GitHub Actions, Branch Protection & AWS SNS Alerts](#10-phase-9-automated-cicd-with-github-actions-branch-protection--aws-sns-alerts)
11. [Production Troubleshooting & Key Engineering Lessons Learned](#11-production-troubleshooting--key-engineering-lessons-learned)

---

## 1. Architecture Overview & Monthly Cost Estimate

### 1.1. Master Architecture Diagrams

#### A. VPC Network Topology, Edge Gateway & Outbound Flows (`eu-central-1`)

```mermaid
%%{init: {'themeVariables': {'fontSize': '16px'}, 'flowchart': {'nodeSpacing': 35, 'rankSpacing': 45}}}%%
flowchart LR
    Visitor["Global Visitors\n(Browser)"]
    IGW["AWS Internet\nGateway"]

    subgraph VPC["AWS VPC (10.0.0.0/16) — Frankfurt (eu-central-1)"]
        subgraph Pub["Public Subnet (10.0.0.0/20)"]
            Bastion["Public-Edge-Server: t4g.nano\n(EIP: 203.0.113.10 / Priv: 10.0.14.234)\n• Nginx SSL Termination\n• Linux iptables NAT Instance\n• SSH Bastion (:22)\n• node_exporter (:9100)"]
        end

        subgraph Priv["Private Subnet (10.0.128.0/20)"]
            Core["Private-Core-Server: t3.small\n(Priv: 10.0.134.244 — No Public IP)\n• Portfolio Stack (/opt/Portfolio)\n• PostgreSQL 16 (portfolio-db)\n• Central Monitoring (/opt/monitoring)"]
        end
    end

    Gemini["Claude API\n& Google OAuth"]
    CW["AWS CloudWatch\nLogs (/portfolio/production)"]
    SNS["AWS SNS Topic\n(portfolio-deploy-alerts)"]

    Visitor -->|"HTTPS :443"| IGW --> Bastion
    Bastion -->|"HTTP Proxy (:80 / :3000)\n10.0.134.244"| Core
    Core -->|"Outbound via NAT ENI"| Bastion --> IGW --> Gemini
    Core -.->|"awslogs driver"| CW
    Core -.->|"aws sns publish"| SNS
```

#### B. Global Media Delivery (CloudFront CDN + Private S3 with OAC)

```mermaid
%%{init: {'themeVariables': {'fontSize': '16px'}, 'flowchart': {'nodeSpacing': 40, 'rankSpacing': 50}}}%%
flowchart LR
    Reader["Global Reader\n(Asia / Australia / EU / US)"]
    CF["Amazon CloudFront CDN\n(https://cdn.lbapps.dev)\n< 20ms Global Edge Cache"]
    S3[("Amazon S3 Bucket\n(portfolio-media-123456789012)\nPrivate - OAC Only")]
    S3EP["S3 Gateway\nVPC Endpoint\n(Free Internal Route)"]
    Backend["Portfolio FastAPI\n(/opt/Portfolio)\n(10.0.134.244)"]

    Reader -->|"1. Load Thumbnail / Diagram"| CF
    CF -->|"2. Origin Access Control (SigV4)"| S3
    Backend -->|"3. Admin Uploads Media"| S3EP --> S3
```

#### C. Central Monitoring Hub (`grafana.lbapps.dev`), DBeaver Tunnel & CI/CD Pipeline

```mermaid
%%{init: {'themeVariables': {'fontSize': '16px'}, 'flowchart': {'nodeSpacing': 35, 'rankSpacing': 45}}}%%
flowchart LR
    subgraph AdminAccess["Admin & CI/CD Automation"]
        Admin["Admin Mac\n(Browser & DBeaver)"]
        GHA["GitHub Actions\n(CI Gates + CD)"]
        Email["Admin Email Inbox\n(AWS SNS Alert)"]
    end

    subgraph PublicNode["Public-Edge-Server: t4g.nano (10.0.14.234)"]
        Bastion["Nginx SSL Proxy + SSH Bastion (:22)"]
        PubExp["public-node-exporter\n(:9100)"]
    end

    subgraph PrivateServer["Private-Core-Server: t3.small (10.0.134.244)"]
        subgraph MonHub["Central Monitoring (/opt/monitoring)"]
            Graf["central-grafana\n(:3000)"]
            Prom["central-prometheus\n(:9090)"]
            PrivExp["private-node-exporter\n(:9100)"]
        end

        subgraph AppStack["Portfolio Stack (/opt/Portfolio)"]
            FE["portfolio-frontend\n(Nginx :80)"]
            API["portfolio-backend\n(FastAPI :8000 /metrics)"]
            DB[("portfolio-db\n(PostgreSQL 16 :5432)")]
            PGExp["portfolio-pg-exporter\n(:9187)"]
        end
    end

    Admin -->|"https://grafana.lbapps.dev"| Bastion --> Graf
    Admin -->|"SSH ProxyJump -> 127.0.0.1:5432"| Bastion -.-> DB
    GHA -->|"SSH ProxyJump Deploy"| Bastion -.-> AppStack
    AppStack -.->|"aws sns publish"| Email
    Graf --> Prom
    Prom -->|"Scrape Metrics"| API & PGExp & PrivExp & PubExp
```

#### D. Application Container & Clean Architecture Overview

![Portfolio High-Level Architecture](./diagrams/portfolio-high-level.svg)

### 1.2. Monthly Cost Breakdown (Frankfurt `eu-central-1`)

| Component | Configuration Details | Monthly Cost (USD) | Notes |
| :--- | :--- | :--- | :--- |
| **EC2 Private (`t3.small`)** | 2 vCPU, 2 GiB RAM (+ 2 GiB Swap), 24/7 | **$15.20** | Hosts Portfolio Stack + PostgreSQL 16 + Central Monitoring Hub |
| **EC2 Public (`t4g.nano`)** | 2 vCPU ARM64, 0.5 GiB RAM, 24/7 | **$3.30** | Hosts Nginx SSL Proxy + Linux NAT + SSH Bastion + `node_exporter` |
| **Public IPv4 Address** | 1 Elastic IP (`203.0.113.10`) on `t4g.nano` | **$3.65** | `$0.005/hr` (Private EC2 has no public IP, costing `$0`) |
| **EBS Storage (`gp3` SSD)** | 25 GB (`t3.small`) + 8 GB (`t4g.nano`) = 33 GB | **$3.17** | `$0.096/GB/month` in Frankfurt |
| **Amazon S3** | `portfolio-media-123456789012` (~5 GB) | **$0.12** | S3 Standard (`$0.0245/GB`) + Free S3 Gateway VPC Endpoint |
| **Amazon CloudFront CDN** | `cdn.lbapps.dev` (< 1 TB / month) | **$0.00** | AWS *Always Free* tier (1 TB transfer + 10M requests/mo) |
| **Amazon CloudWatch Logs** | `/portfolio/production` (< 5 GB / month) | **$0.00** | AWS *Always Free* tier (5 GB/mo ingestion, 14-day retention) |
| **Amazon SNS** | `portfolio-deploy-alerts` email notifications | **$0.00** | AWS *Always Free* tier (first 1,000 email notifications/mo free) |
| **SSL & CI/CD** | Let's Encrypt + AWS ACM + GitHub Actions | **$0.00** | 100% Free |
| **TOTAL** | **Complete Production Architecture** | **~$25.44 / month** | Saves ~$56/month vs. Managed NAT Gateway + Application Load Balancer |

---

## 2. Phase 1: Local Codebase Preparation & Production Enhancements

### Step 1.1: Runtime Frontend Login Configuration (`frontend/Dockerfile`)

Google Client ID is fetched from backend `/api/analytics/login-options` with
`Cache-Control: no-store`. The frontend waits for runtime settings, so no
`VITE_GOOGLE_CLIENT_ID` build argument or frontend environment file is needed.
Deploy this runtime-capable code once; later client-ID changes require only backend
recreation and a page reload. Generic future `VITE_*` values remain build-time unless
explicitly implemented through a safe public runtime endpoint.

```dockerfile
# Build stage
FROM node:20-alpine as build

WORKDIR /app

# Install dependencies
COPY package*.json ./
RUN npm ci

# Copy source and build
COPY . .
RUN npm run build

# Serve stage
FROM nginx:alpine
COPY --from=build /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY docker-entrypoint-local-admin.sh /docker-entrypoint.d/40-local-admin.sh
RUN chmod 755 /docker-entrypoint.d/40-local-admin.sh

EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]
```

### Step 1.2: Frontend Nginx Reverse Proxy, Rate Limiting & CDN Fallback (`frontend/nginx.conf`)
- Rate-limits `/api/chat` (`6r/m` with `burst=3`) to protect the model API quota.
- Proxies `/api/`, `/metrics`, `/diagrams/`, and `/mcp/` to `backend:8000`.
- Redirects any direct `/images/` requests (`302`) to `https://cdn.lbapps.dev$request_uri`.

```nginx
limit_req_zone $binary_remote_addr zone=chat_limit:10m rate=6r/m;

upstream backend_cluster {
    server backend:8000;
    keepalive 128;
}

server {
    listen 80;
    server_name localhost;
    client_max_body_size 20M;

    proxy_buffer_size 128k;
    proxy_buffers 4 256k;
    proxy_busy_buffers_size 256k;

    location = /api/chat {
        limit_req zone=chat_limit burst=3 nodelay;
        limit_req_status 429;
        proxy_pass http://backend_cluster;
        proxy_http_version 1.1;
        proxy_set_header Connection "";
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    location /api/ {
        proxy_pass http://backend_cluster;
        proxy_http_version 1.1;
        proxy_set_header Connection "";
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    location = /metrics {
        proxy_pass http://backend_cluster/metrics;
        proxy_http_version 1.1;
        proxy_set_header Connection "";
        proxy_set_header Host $host;
    }

    location /diagrams/ {
        proxy_pass http://backend_cluster;
        proxy_http_version 1.1;
        proxy_set_header Connection "";
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    location /mcp/ {
        proxy_pass http://backend_cluster;
        proxy_http_version 1.1;
        proxy_set_header Connection "";
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    location /images/ {
        return 302 https://cdn.lbapps.dev$request_uri;
    }

    location / {
        root /usr/share/nginx/html;
        index index.html index.htm;
        try_files $uri $uri/ /index.html;
    }
}
```

### Step 1.3: Reverse-Proxy Origin Validation & Real Client IP Extraction (`backend`)
1. **HTTPS Origin Support Behind Two-Hop Nginx (`backend/app/bootstrap.py`)**:
   Because Public Nginx terminates SSL (`https://portfolio.lbapps.dev`) and forwards plain HTTP (`http://10.0.134.244:80`) to Private Nginx $\rightarrow$ FastAPI, `request.url.scheme` inside FastAPI is `http` while the browser sends `Origin: https://portfolio.lbapps.dev`. The origin middleware accepts both `http://{request.url.netloc}` and `https://{request.url.netloc}`.
2. **Real Client IP Across Two Nginx Hops (`backend/app/adapters/inbound/http/analytics_routes.py`)**:
   Reads the first comma-separated public IP from `X-Forwarded-For` before falling back to `X-Real-IP` so visitor analytics log the real user IP rather than the Public Edge EC2's internal VPC IP.
3. **Dynamic S3/CloudFront URL Rewriting (`backend/app/adapters/outbound/storage/media_storage.py`)**:
   When `USE_S3_MEDIA=true` and `CDN_BASE_URL=https://cdn.lbapps.dev`, `MediaStorageAdapter` automatically rewrites project `thumbnail` paths and all `<img src="/images/...">` and `<a href="/images/...">` tags in `body_html` to `https://cdn.lbapps.dev/images/...`.

### Step 1.4: Production Compose Stack (`docker-compose.prod.yml`)

Both local and production backend services import the single ignored root `.env`
using `env_file`, with no backend `environment` block. All deployment values live in
`.env`; Python validates production settings and builds the database URL. See the runtime runbook for
Session Manager setup, apply/rollback steps and the required Nginx reload.

```yaml
services:
  db:
    image: postgres:16-alpine
    container_name: portfolio-db
    restart: always
    environment:
      POSTGRES_DB: ${POSTGRES_DB:?Set POSTGRES_DB in .env}
      POSTGRES_USER: ${POSTGRES_USER:?Set POSTGRES_USER in .env}
      POSTGRES_PASSWORD: ${DB_PASSWORD:?Set DB_PASSWORD in .env}
    ports:
      - "127.0.0.1:5432:5432"
    volumes:
      - pgdata:/var/lib/postgresql/data
    networks:
      - portfolio_internal
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U ${POSTGRES_USER:?Set POSTGRES_USER in .env} -d ${POSTGRES_DB:?Set POSTGRES_DB in .env}"]
      interval: 10s
      timeout: 5s
      retries: 5
    logging:
      driver: awslogs
      options:
        awslogs-region: ${AWS_REGION:?Set AWS_REGION in .env}
        awslogs-group: /portfolio/production
        awslogs-stream: postgres-db
        awslogs-create-group: "true"

  postgres-exporter:
    image: prometheuscommunity/postgres-exporter:v0.15.0
    container_name: portfolio-pg-exporter
    restart: always
    environment:
      # Keep credentials out of the exporter DSN (including whitespace passwords).
      DATA_SOURCE_NAME: "host=${DB_HOST:?Set DB_HOST in .env} port=${DB_PORT:?Set DB_PORT in .env} dbname=${POSTGRES_DB:?Set POSTGRES_DB in .env} sslmode=disable"
      PGUSER: ${POSTGRES_USER:?Set POSTGRES_USER in .env}
      PGPASSWORD: ${DB_PASSWORD:?Set DB_PASSWORD in .env}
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
    # Read all backend runtime keys from the single ignored root .env.
    env_file:
      - ./.env
    tmpfs:
      - /tmp/portfolio-documents:rw,noexec,nosuid,size=64m,mode=1777
    volumes:
      - media_uploads:/app/data/uploads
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
        awslogs-region: ${AWS_REGION:?Set AWS_REGION in .env}
        awslogs-group: /portfolio/production
        awslogs-stream: fastapi-backend
        awslogs-create-group: "true"

  frontend:
    build:
      context: ./frontend
    container_name: portfolio-frontend
    tmpfs:
      - /tmp/portfolio-request-body:rw,noexec,nosuid,size=64m,mode=1777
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
        awslogs-region: ${AWS_REGION:?Set AWS_REGION in .env}
        awslogs-group: /portfolio/production
        awslogs-stream: nginx-frontend
        awslogs-create-group: "true"

volumes:
  media_uploads:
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

### Step 2.1: Create VPC, Subnets, Internet Gateway & S3 Gateway Endpoint
1. Go to **VPC Dashboard** $\rightarrow$ **Create VPC** $\rightarrow$ Select **VPC and more**:
   - **Name tag auto-generation**: `portfolio`
   - **IPv4 CIDR block**: `10.0.0.0/16`
   - **Number of Availability Zones (AZs)**: `1` (`eu-central-1a` — avoids cross-AZ data transfer fees).
   - **Number of public subnets**: `1` (AWS defaults to `10.0.0.0/20` or customize to `10.0.1.0/24`).
   - **Number of private subnets**: `1` (AWS defaults to `10.0.128.0/20` or customize to `10.0.2.0/24`).
   - **NAT gateways**: Select **`None`** *(saves ~$38/mo; we use our `t4g.nano` Linux NAT instance instead)*.
   - **VPC endpoints**: Select **`S3 Gateway`** *(100% Free; attaches to route tables so S3 traffic stays on the internal AWS backbone)*.
   - Click **Create VPC**.
2. **Enable Auto-Assign Public IPv4 on the Public Subnet**:
   - Go to **VPC $\rightarrow$ Subnets**, select `portfolio-subnet-public1-eu-central-1a` $\rightarrow$ **Actions $\rightarrow$ Edit subnet settings** $\rightarrow$ check **Enable auto-assign public IPv4 address** $\rightarrow$ **Save**.

### Step 2.2: Configure Security Groups

#### 1. `portfolio-public-edge-sg` (For `Public-Edge-Server` `t4g.nano`)
- **Inbound Rules**:
  | Type | Port | Source | Purpose |
  | :--- | :--- | :--- | :--- |
  | `SSH` | `22` | `0.0.0.0/0` | Allows key-based SSH from your Mac, DBeaver, and GitHub Actions dynamic runners |
  | `HTTP` | `80` | `0.0.0.0/0` | Public web traffic & Let's Encrypt ACME HTTP-01 challenge |
  | `HTTPS` | `443` | `0.0.0.0/0` | HTTPS traffic for `portfolio.lbapps.dev`, `lbapps.dev`, and `grafana.lbapps.dev` |
  | `All traffic` | `All` | `10.0.0.0/16` (or `10.0.128.0/20`) | Accepts outbound traffic from the Private Subnet for Linux NAT routing |
  | `Custom TCP` | `9100` | `portfolio-private-core-sg` | Allows `central-prometheus` on Private EC2 to scrape `node_exporter` on Public EC2 |
- **Outbound Rules**: `All traffic` $\rightarrow$ `0.0.0.0/0`.

#### 2. `portfolio-private-core-sg` (For `Private-Core-Server` `t3.small`)
- **Inbound Rules**:
  | Type | Port | Source | Purpose |
  | :--- | :--- | :--- | :--- |
  | `SSH` | `22` | `portfolio-public-edge-sg` | Allows SSH ProxyJump and DBeaver SSH port forwarding from Public Bastion |
  | `HTTP` | `80` | `portfolio-public-edge-sg` | Allows Public Nginx to reverse-proxy to `portfolio-frontend` |
  | `Custom TCP` | `3000` | `portfolio-public-edge-sg` | Allows Public Nginx to reverse-proxy to `central-grafana` |
- **Outbound Rules**: `All traffic` $\rightarrow$ `0.0.0.0/0` *(routed via the Private Route Table to the Public Edge ENI)*.

### Step 2.3: Create IAM Role for the Private Instance (`portfolio-ec2-s3-role`)
1. Go to **IAM $\rightarrow$ Roles $\rightarrow$ Create role $\rightarrow$ AWS service (EC2)**.
2. Attach managed policies:
   - `CloudWatchAgentServerPolicy` (allows Docker `awslogs` driver to create `/portfolio/production` log group/streams).
   - `AmazonSNSFullAccess` (allows `aws sns publish` to send deployment notification emails).
3. Add an inline policy named `portfolio-s3-media-policy` for least-privilege access to the media S3 bucket (`portfolio-media-123456789012`):
   ```json
   {
     "Version": "2012-10-17",
     "Statement": [
       {
         "Sid": "ListMediaBucket",
         "Effect": "Allow",
         "Action": ["s3:ListBucket"],
         "Resource": ["arn:aws:s3:::portfolio-media-123456789012"]
       },
       {
         "Sid": "ReadWriteMediaObjects",
         "Effect": "Allow",
         "Action": ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"],
         "Resource": ["arn:aws:s3:::portfolio-media-123456789012/*"]
       }
     ]
   }
   ```
4. Name the role **`portfolio-ec2-s3-role`**.

---

## 4. Phase 3: Public Edge Instance Setup (`t4g.nano` — NAT Instance, Bastion, Nginx Edge & Node Exporter)

### Step 3.1: Launch EC2 `t4g.nano` & Associate Elastic IP
1. **EC2 Dashboard $\rightarrow$ Launch instance**:
   - **Name**: `Public-Edge-Server`
   - **AMI**: `Amazon Linux 2023 AMI` (**Architecture: `64-bit (Arm)`** for Graviton `t4g`).
   - **Instance type**: `t4g.nano` (2 vCPU, 0.5 GiB RAM).
   - **Key pair**: `portfolio-lb` (`~/.ssh/portfolio-lb.pem`, `chmod 400 ~/.ssh/portfolio-lb.pem`).
   - **Network settings**:
     - **VPC**: `portfolio-vpc`
     - **Subnet**: `portfolio-subnet-public1-eu-central-1a`
     - **Security group**: `portfolio-public-edge-sg`
   - **Storage**: `8 GiB gp3`.
2. **Associate Elastic IP**:
   - Go to **EC2 $\rightarrow$ Elastic IPs $\rightarrow$ Allocate Elastic IP address $\rightarrow$ Associate** with `Public-Edge-Server` (e.g., `203.0.113.10`).

### Step 3.2: Disable Source/Destination Check & Point Private Route Table to Public ENI
1. **Disable Source/Destination Check**:
   - Select `Public-Edge-Server` $\rightarrow$ **Actions $\rightarrow$ Networking $\rightarrow$ Change source/destination check** $\rightarrow$ Check **Stop** $\rightarrow$ **Save**.
2. **Route Private Subnet Outbound Traffic to Public Edge ENI**:
   - Copy the **Network Interface ID (`eni-xxxx`)** from `Public-Edge-Server`'s **Networking** tab.
   - Go to **VPC $\rightarrow$ Route Tables** $\rightarrow$ Select `portfolio-rtb-private1-eu-central-1a`.
   - **Routes $\rightarrow$ Edit routes $\rightarrow$ Add route**:
     - **Destination**: `0.0.0.0/0`
     - **Target**: Select **Network Interface** $\rightarrow$ choose `eni-xxxx` of `Public-Edge-Server`.
   - Click **Save changes**.

### Step 3.3: Configure Linux NAT Masquerade, Nginx, Certbot & Node Exporter on `Public-Edge-Server`
SSH into `Public-Edge-Server` (`ssh portfolio-lb`) and run:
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
sudo service iptables save
sudo systemctl enable --now iptables

# 4. Install Nginx and Certbot
sudo dnf install -y nginx certbot python3-certbot-nginx
sudo systemctl enable --now nginx

# 5. Install lightweight Node Exporter binary (ARM64) for Prometheus monitoring
cd /tmp
curl -sSL https://github.com/prometheus/node_exporter/releases/download/v1.8.2/node_exporter-1.8.2.linux-arm64.tar.gz -o node_exporter.tar.gz
tar xzf node_exporter.tar.gz
sudo mv node_exporter-1.8.2.linux-arm64/node_exporter /usr/local/bin/
rm -rf node_exporter*

sudo tee /etc/systemd/system/node_exporter.service > /dev/null << 'EOF'
[Unit]
Description=Prometheus Node Exporter
After=network.target

[Service]
User=nobody
ExecStart=/usr/local/bin/node_exporter
Restart=always

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable --now node_exporter
```

---

## 5. Phase 4: Private Core Instance Setup (`t3.small` — Core App, DB & Central Monitoring)

### Step 4.1: Launch EC2 `t3.small` in the Private Subnet
1. **EC2 Dashboard $\rightarrow$ Launch instance**:
   - **Name**: `Private-Core-Server`
   - **AMI**: `Amazon Linux 2023 AMI` (**Architecture: `64-bit (x86)`**).
   - **Instance type**: `t3.small` (2 vCPU, 2 GiB RAM).
   - **Key pair**: `portfolio-lb`.
   - **Network settings**:
     - **VPC**: `portfolio-vpc`
     - **Subnet**: `portfolio-subnet-private1-eu-central-1a`
     - **Auto-assign public IP**: `Disable` *(Strictly no public IP)*.
     - **Security group**: `portfolio-private-core-sg`.
   - **Advanced details $\rightarrow$ IAM instance profile**: Select **`portfolio-ec2-s3-role`**.
   - **Storage**: `25 GiB gp3`.

### Step 4.2: Configure SSH `ProxyJump` on Your Mac (`~/.ssh/config`)
Add these entries to `~/.ssh/config` on your Mac (using the actual Elastic IP and Private IP assigned by AWS):
```ssh-config
Host portfolio-lb
    HostName 203.0.113.10
    User ec2-user
    IdentityFile ~/.ssh/portfolio-lb.pem

Host portfolio-app
    HostName 10.0.134.244
    User ec2-user
    IdentityFile ~/.ssh/portfolio-lb.pem
    ProxyJump portfolio-lb
```
Connect with a single command:
```bash
ssh portfolio-app
```
Verify outbound internet access through the Public Edge NAT instance:
```bash
curl -I https://generativelanguage.googleapis.com
```

### Step 4.3: Configure 2GB Swap, Install Docker & Compose Plugins on `Private-Core-Server`
> [!IMPORTANT]
> On Amazon Linux 2023, `curl-minimal` is pre-installed by default. Do **not** include `curl` in `sudo dnf install` or it will conflict with `curl-minimal`. Also use `dd` (not `fallocate`) to create `/swapfile` on Amazon Linux 2023's XFS root filesystem.

```bash
sudo dnf update -y

# 1. Create a 2GB Swap file (using dd for Amazon Linux 2023 XFS filesystem)
sudo dd if=/dev/zero of=/swapfile bs=128M count=16 status=progress
sudo chmod 600 /swapfile
sudo mkswap /swapfile
sudo swapon /swapfile
echo '/swapfile swap swap defaults 0 0' | sudo tee -a /etc/fstab

# 2. Install Git and Docker Engine (omit 'curl' to avoid curl-minimal conflict)
sudo dnf install -y git wget tar docker
sudo systemctl enable --now docker
sudo usermod -aG docker ec2-user

# 3. Install Docker Compose v2 & Docker Buildx CLI Plugins
sudo mkdir -p /usr/local/lib/docker/cli-plugins /usr/libexec/docker/cli-plugins
sudo curl -SL "https://github.com/docker/compose/releases/latest/download/docker-compose-linux-$(uname -m)" \
  -o /usr/local/lib/docker/cli-plugins/docker-compose
sudo chmod +x /usr/local/lib/docker/cli-plugins/docker-compose
sudo cp /usr/local/lib/docker/cli-plugins/docker-compose /usr/libexec/docker/cli-plugins/

BUILDX_VERSION=$(curl -s https://api.github.com/repos/docker/buildx/releases/latest | grep '"tag_name":' | sed -E 's/.*"([^"]+)".*/\1/')
sudo curl -SL "https://github.com/docker/buildx/releases/download/${BUILDX_VERSION}/buildx-${BUILDX_VERSION}.linux-amd64" \
  -o /usr/local/lib/docker/cli-plugins/docker-buildx
sudo chmod +x /usr/local/lib/docker/cli-plugins/docker-buildx
sudo cp /usr/local/lib/docker/cli-plugins/docker-buildx /usr/libexec/docker/cli-plugins/

newgrp docker

# 4. Create shared external Docker network for Central Monitoring and all services
docker network create monitoring_net
```

---

## 6. Phase 5: Central Monitoring Hub Deployment (`grafana.lbapps.dev`) & `k6` Load Testing

We deploy the Central Monitoring Hub in `/opt/monitoring` on `Private-Core-Server` and mount the version-controlled Grafana provisioning directory from `/opt/Portfolio/infra/monitoring/grafana/provisioning` so datasources and dashboards load automatically on startup.

### Step 5.1: Create `/opt/monitoring/prometheus.yml`
```bash
sudo mkdir -p /opt/monitoring
sudo chown -R ec2-user:ec2-user /opt/monitoring
cat << 'EOF' > /opt/monitoring/prometheus.yml
global:
  scrape_interval: 15s
  evaluation_interval: 15s

scrape_configs:
  - job_name: "prometheus"
    static_configs:
      - targets: ["localhost:9090"]

  - job_name: "ec2-nodes"
    static_configs:
      - targets: ["private-node-exporter:9100"]
        labels:
          instance_name: "Private-Core-Server (t3.small)"
      - targets: ["10.0.14.234:9100"]
        labels:
          instance_name: "Public-Edge-Server (t4g.nano)"

  - job_name: "portfolio-backend"
    metrics_path: "/metrics"
    static_configs:
      - targets: ["portfolio-backend:8000"]

  - job_name: "portfolio-postgres"
    static_configs:
      - targets: ["portfolio-pg-exporter:9187"]
EOF
```

### Step 5.2: Create `/opt/monitoring/docker-compose.yml` & Launch
```bash
cat << 'EOF' > /opt/monitoring/docker-compose.yml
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
      - GF_SERVER_ROOT_URL=https://grafana.lbapps.dev
      - GF_SERVER_DOMAIN=grafana.lbapps.dev
      - GF_SECURITY_ADMIN_USER=${GRAFANA_ADMIN_USER:-admin}
      - GF_SECURITY_ADMIN_PASSWORD=${GRAFANA_ADMIN_PASSWORD}
      - GF_USERS_ALLOW_SIGN_UP=false
      - GF_DASHBOARDS_DEFAULT_HOME_DASHBOARD_PATH=/etc/grafana/provisioning/dashboards/portfolio-overview.json
    volumes:
      - /opt/Portfolio/infra/monitoring/grafana/provisioning:/etc/grafana/provisioning:ro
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
EOF

echo "GRAFANA_ADMIN_PASSWORD=YOUR_STRONG_GRAFANA_PASSWORD" > /opt/monitoring/.env
chmod 600 /opt/monitoring/.env
cd /opt/monitoring && docker compose up -d
```

### Step 5.3: Stress-Test Capacity with Grafana `k6`
Run the `k6` load test (`infra/monitoring/k6/stress_test.js`, tuned to `30 VUs` for `t3.small`) from `/opt/Portfolio`:
```bash
docker run --rm -i --network monitoring_net \
  -e BASE_URL=http://portfolio-frontend \
  -e MAX_VUS=30 \
  grafana/k6 run - < /opt/Portfolio/infra/monitoring/k6/stress_test.js
```

---

## 7. Phase 6: Portfolio Service Deployment (`/opt/Portfolio`), PostgreSQL Restore & DBeaver SSH Tunnel

### Step 6.1: Configure GitHub Deploy Key & Clone Repository into `/opt/Portfolio`
On `Private-Core-Server` (`portfolio-app`), generate an SSH deploy key so `git fetch` / `git pull` works without interactive passwords:
```bash
ssh-keygen -t ed25519 -C "portfolio-prod-deploy-key" -f ~/.ssh/github_deploy_key -N ""
cat ~/.ssh/github_deploy_key.pub
```
Add that public key to **GitHub Repository $\rightarrow$ Settings $\rightarrow$ Deploy keys $\rightarrow$ Add deploy key** (Read-only). Then configure `~/.ssh/config` on `portfolio-app` and clone into `/opt/Portfolio`:
```bash
cat << 'EOF' >> ~/.ssh/config
Host github.com
    HostName github.com
    User git
    IdentityFile ~/.ssh/github_deploy_key
    StrictHostKeyChecking no
EOF
chmod 600 ~/.ssh/config

sudo mkdir -p /opt/Portfolio
sudo chown -R ec2-user:ec2-user /opt/Portfolio
git clone git@github.com:binhlam/Portfolio.git /opt/Portfolio
cd /opt/Portfolio
```

Create or update the single `/opt/Portfolio/.env` using the current root
[`.env.example`](../.env.example). Preserve the existing PostgreSQL credentials.
**Before deploying this revision**, add `APP_ENV=production`, the actual `DB_HOST`
and `DB_PORT` (`db`/`5432` for the existing Compose database), `POSTGRES_USER` and
`POSTGRES_DB`; keep `DB_PASSWORD` unchanged. Set `ALLOW_DEV_ADMIN_LOGIN=false`, empty
`LOCAL_ADMIN_PROXY_TOKEN` and `AWS_EC2_METADATA_DISABLED=false` for instance-role use.
Configure Google login, S3/CDN, region, SNS and monitoring values in that same file; the deployment writes the Claude API key into it.
Do not use retired full-URL variables or a second backend/frontend env file.
Follow [the migration and Session Manager runbook](runtime-configuration.md).

Launch the production containers:
```bash
chmod 600 /opt/Portfolio/.env
docker compose -f /opt/Portfolio/docker-compose.prod.yml up -d --build
```

### Step 6.2: Dump Local PostgreSQL Database & Restore to Private Server
Run on your **local Mac**:
```bash
# 1. Export local PostgreSQL database (using local Mac DB user 'binhlam')
pg_dump -h localhost -U binhlam -d portfolio \
  --clean --if-exists --no-owner --no-privileges \
  -f portfolio_backup.sql

# 2. Copy the dump file via ProxyJump directly to portfolio-app
scp portfolio_backup.sql portfolio-app:~/

# 3. Restore into the portfolio-db container on portfolio-app
ssh portfolio-app "docker compose -f /opt/Portfolio/docker-compose.prod.yml exec -T db psql -U portfolio_owner -d portfolio < ~/portfolio_backup.sql && rm ~/portfolio_backup.sql"
```

### Step 6.3: Connect DBeaver on Your Mac to PostgreSQL in the Private Subnet
Because `portfolio-db` binds `127.0.0.1:5432:5432` on `Private-Core-Server`:
1. Open an SSH local port-forwarding tunnel from your Mac (or configure Jump Host in DBeaver):
   ```bash
   ssh -f -N -L 15432:127.0.0.1:5432 portfolio-app
   ```
2. In **DBeaver**, create a PostgreSQL connection to:
   - **Host**: `127.0.0.1` | **Port**: `15432`
   - **Database**: `portfolio` | **Username**: `portfolio_owner` | **Password**: `<DB_PASSWORD>`

---

## 8. Phase 7: AWS S3, Global CloudFront CDN (`cdn.lbapps.dev`) & Stateless Media Migration

### Step 7.1: Create Private S3 Bucket (`eu-central-1`)
1. Go to **AWS Console $\rightarrow$ S3 $\rightarrow$ Create bucket**:
   - **AWS Region**: `Europe (Frankfurt) eu-central-1`
   - **Bucket name**: `portfolio-media-123456789012` (`portfolio-media-<ACCOUNT_ID>`)
   - **Block Public Access**: Keep **Block all public access** checked ON.
   - Click **Create bucket**.

### Step 7.2: Request ACM Certificate in `us-east-1` & Create CloudFront Distribution (2026 AWS UI)
1. **Request SSL Certificate in `us-east-1` (N. Virginia)**:
   - Open **AWS Certificate Manager (ACM)** and switch the top-right region selector to **US East (N. Virginia) `us-east-1`** *(CloudFront requires certificates in `us-east-1`)*.
   - Request a public certificate for **`cdn.lbapps.dev`** using **DNS validation**.
   - Add the ACM CNAME validation record in Namecheap Advanced DNS (strip `.lbapps.dev` from the Host field) and wait 1–2 minutes until Status shows **`Issued`**.
2. **Create CloudFront Distribution (3-Step Wizard)**:
   - **Step 1 (Get started)**:
     - **Distribution name**: `portfolio-cdn`
     - **Distribution type**: `Single website or app`
     - **Custom domain**: Enter `cdn.lbapps.dev` and select the `us-east-1` ACM certificate.
   - **Step 2 (Specify origin)**:
     - **Origin type**: `Amazon S3`
     - **S3 bucket**: Select `portfolio-media-123456789012.s3.eu-central-1.amazonaws.com`
     - **Origin access**: Keep **Allow private S3 bucket access to CloudFront (Recommended)** selected *(CloudFront automatically creates the Origin Access Control and automatically applies the S3 Bucket Policy)*.
     - **Cache settings**: Keep **Use recommended cache settings tailored to S3 content (`CachingOptimized`)** selected.
   - **Step 3 (Enable security)**:
     - Select **Do not enable security protections** *(WAF is unnecessary for read-only static images and costs ~$14/mo)*.
   - Click **Create distribution**.

### Step 7.3: Sync Media to S3 & Remove `frontend/public/images/` from Git
1. Upload all existing images to S3 under the `images/` prefix:
   ```bash
   aws s3 sync frontend/public/images/ s3://portfolio-media-123456789012/images/ \
     --region eu-central-1 \
     --cache-control "public, max-age=31536000, immutable"
   ```
2. Remove `frontend/public/images/` from the Git repository (`git rm -rf frontend/public/images`) and add `frontend/public/images/` to `.gitignore` so all media lives exclusively in S3 + CloudFront (`https://cdn.lbapps.dev/images/...`).

---

## 9. Phase 8: Custom `.dev` Domain DNS (Namecheap) & SSL Certificates (Certbot)

### Step 8.1: Configure DNS Records on Namecheap (`lbapps.dev`)
In Namecheap **Domain List $\rightarrow$ `lbapps.dev` $\rightarrow$ Manage $\rightarrow$ Advanced DNS**:

| Type | Host | Value | TTL | Purpose |
| :--- | :--- | :--- | :--- | :--- |
| **A Record** | `@` | `203.0.113.10` | Automatic | Root domain (`lbapps.dev`) |
| **A Record** | `*` | `203.0.113.10` | Automatic | Wildcard subdomains (`portfolio.lbapps.dev`, `grafana.lbapps.dev`, etc.) |
| **CNAME Record** | `cdn` | `<dxxxx.cloudfront.net>` | Automatic | Global CloudFront CDN (`cdn.lbapps.dev`) |
| **CNAME Record** | `_xxxx.cdn` | `_yyyy.acm-validations.aws.` | Automatic | ACM certificate DNS validation |

### Step 8.2: Configure Nginx Reverse Proxy & Certbot SSL on `Public-Edge-Server`
On `Public-Edge-Server` (`ssh portfolio-lb`), create `/etc/nginx/conf.d/portfolio.conf`:

```nginx
# 1. Portfolio Application (portfolio.lbapps.dev & lbapps.dev)
server {
    listen 80;
    server_name portfolio.lbapps.dev lbapps.dev www.lbapps.dev;
    client_max_body_size 20M;

    location / {
        proxy_pass http://10.0.134.244:80;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}

# 2. Central Monitoring Portal (grafana.lbapps.dev)
server {
    listen 80;
    server_name grafana.lbapps.dev;

    location / {
        proxy_pass http://10.0.134.244:3000;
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
Validate Nginx and issue Let's Encrypt SSL certificates via Certbot:
```bash
sudo nginx -t && sudo systemctl reload nginx
sudo certbot --nginx -d portfolio.lbapps.dev -d lbapps.dev -d www.lbapps.dev -d grafana.lbapps.dev
```

### Step 8.3: Update Google Cloud Console OAuth 2.0 Client
In **Google Cloud Console $\rightarrow$ APIs & Services $\rightarrow$ Credentials $\rightarrow$ OAuth 2.0 Client IDs**:
- Under **Authorized JavaScript origins**, add **`https://portfolio.lbapps.dev`** (and `https://lbapps.dev`).

---

## 10. Phase 9: Automated CI/CD with GitHub Actions, Branch Protection & AWS SNS Alerts

### Step 9.1: Configure GitHub Actions Repository Secrets (Not Variables!)
> [!WARNING]
> Always store credentials under the **Secrets** tab (`${{ secrets.* }}`), **not** the **Variables** tab (`${{ vars.* }}`). Secrets are encrypted write-only and masked (`***`) in workflow logs, whereas Variables are stored and logged in plain text.

In **GitHub Repository $\rightarrow$ Settings $\rightarrow$ Secrets and variables $\rightarrow$ Actions $\rightarrow$ Secrets tab**, add:
1. **`BASTION_HOST`**: `203.0.113.10`
2. **`PRIVATE_HOST`**: `10.0.134.244`
3. **`SSH_PRIVATE_KEY`**: Full contents of `~/.ssh/portfolio-lb.pem` (`pbcopy < ~/.ssh/portfolio-lb.pem`)

### Step 9.2: Lock `main` with GitHub Branch Protection Rules
In **GitHub Repository $\rightarrow$ Settings $\rightarrow$ Branches $\rightarrow$ Add classic branch protection rule**:
- **Branch name pattern**: `main`
- Check ✅ **Require status checks to pass before merging**
  - Check ✅ **Require branches to be up to date before merging**
  - Add required status checks: **`frontend-ci`**, **`backend-ci`**, and **`terraform-ci`**
- Check ✅ **Do not allow bypassing the above settings** *(enforces CI checks even for the repository owner/admin)*.

### Step 9.3: Create AWS SNS Topic for Deployment Email Notifications (`eu-central-1`)
1. Go to **AWS Console $\rightarrow$ Simple Notification Service (SNS)** in **`eu-central-1` (Frankfurt)**.
2. Click **Topics $\rightarrow$ Create topic**:
   - **Type**: `Standard`
   - **Name**: `portfolio-deploy-alerts`
   - **Maximum message size**: Keep default `256 KiB`
   - Click **Create topic** (`arn:aws:sns:eu-central-1:123456789012:portfolio-deploy-alerts`).
3. Inside `portfolio-deploy-alerts`, click **Create subscription**:
   - **Protocol**: `Email`
   - **Endpoint**: Your email address
   - Open your email inbox and click **Confirm subscription** in the confirmation email from `no-reply@sns.amazonaws.com`.

### Step 9.4: Production Deployment Job in `.github/workflows/deploy.yml`
```yaml
  deploy-to-aws:
    name: deploy-to-aws
    needs: [frontend-ci, backend-ci, terraform-ci]
    if: (github.ref == 'refs/heads/main' || github.ref == 'refs/heads/production') && github.event_name == 'push'
    runs-on: ubuntu-latest
    steps:
      - name: Deploy to Private EC2 via Bastion ProxyJump
        env:
          SSH_PRIVATE_KEY: ${{ secrets.SSH_PRIVATE_KEY }}
          BASTION_HOST: ${{ secrets.BASTION_HOST }}
          PRIVATE_HOST: ${{ secrets.PRIVATE_HOST }}
        run: |
          if [ -z "$BASTION_HOST" ] || [ -z "$PRIVATE_HOST" ] || [ -z "$SSH_PRIVATE_KEY" ]; then
            echo "AWS Bastion/Private EC2 secrets are not configured yet. Skipping remote SSH deployment."
            exit 0
          fi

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

          ssh private-target << ENDSSH
            set -e
            cd /opt/Portfolio
            git fetch origin ${GITHUB_REF_NAME}
            git reset --hard origin/${GITHUB_REF_NAME}
            docker compose -f docker-compose.prod.yml up -d --build < /dev/null
            docker compose -f docker-compose.prod.yml exec -T backend alembic upgrade head < /dev/null
            docker image prune -f < /dev/null

            echo "Publishing deployment notification to AWS SNS..."
            aws sns publish \
              --region eu-central-1 \
              --topic-arn "arn:aws:sns:eu-central-1:123456789012:portfolio-deploy-alerts" \
              --subject "[Portfolio] Production Deploy Succeeded (${GITHUB_REF_NAME})" \
              --message "Production deployment completed successfully!

          Repository: ${GITHUB_REPOSITORY}
          Branch: ${GITHUB_REF_NAME}
          Commit: ${GITHUB_SHA}
          Triggered by: ${GITHUB_ACTOR}
          Live URL: https://portfolio.lbapps.dev
          Workflow Run: ${GITHUB_SERVER_URL}/${GITHUB_REPOSITORY}/actions/runs/${GITHUB_RUN_ID}" < /dev/null \
              || echo "SNS notification skipped (ensure portfolio-deploy-alerts topic and IAM role permissions exist)."
          ENDSSH
```

---

## 11. Production Troubleshooting & Key Engineering Lessons Learned

| # | Symptom / Issue | Root Cause | Production Fix |
| :--- | :--- | :--- | :--- |
| **1** | `dnf install -y git curl wget tar docker` failed on Amazon Linux 2023 | Amazon Linux 2023 pre-installs `curl-minimal`, which conflicts with the full `curl` package and aborts `dnf`. | Omit `curl` from `dnf install` (`sudo dnf install -y git wget tar docker`). |
| **2** | Admin login showed `GOOGLE_CLIENT_ID is missing` in production Docker despite `.env` having `GOOGLE_CLIENT_ID` | Local `vite.config.ts` loads `../.env` on the host, whereas `frontend/Dockerfile` only copies `./frontend` and bundles static `.js` at build time (`import.meta.env.VITE_*`). | Historical fix used a VITE build argument. Superseded on 20 October 2026: the login UI reads the public client ID from `/api/analytics/login-options`; backend recreation and page reload apply later client-ID changes. |
| **3** | Admin Google Login returned `403 Origin not allowed` (`⛔ Unauthorized email`) on `https://portfolio.lbapps.dev` | Public Edge Nginx terminates SSL (`https`) and proxies plain `http` to Private Core EC2. FastAPI saw `request.url.scheme == "http"` while browser sent `Origin: https://portfolio.lbapps.dev`. | Allow both `http://{request.url.netloc}` and `https://{request.url.netloc}` in `local_origins` middleware in `backend/app/bootstrap.py`. |
| **4** | Clicking an inline article diagram opened `portfolio.lbapps.dev/images/...` (`Page not found`) | `MediaStorageAdapter.resolve_html_media` originally rewrote `<img src="/images/...">` but missed `<a href="/images/...">` wrapping the diagrams. | Extended `resolve_html_media` regex to rewrite `<a href="/images/...">` to `CDN_BASE_URL`, plus added `location /images/` `302` redirect in `frontend/nginx.conf`. |
| **5** | `aws sns publish` at the end of `ssh private-target << ENDSSH` never executed | `docker compose exec -T` inside an SSH heredoc attaches to `stdin` (`fd 0`) and consumes all remaining lines of the heredoc script. | Redirect stdin (`< /dev/null`) on every `docker compose` command inside `<< ENDSSH`. |
