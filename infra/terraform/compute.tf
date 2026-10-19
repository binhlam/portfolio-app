data "aws_ami" "al2023_arm64" {
  count       = var.use_localstack ? 0 : 1
  most_recent = true
  owners      = ["137112412989"] # Amazon Official

  filter {
    name   = "name"
    values = ["al2023-ami-2023.*-kernel-6.1-arm64"]
  }

  filter {
    name   = "virtualization-type"
    values = ["hvm"]
  }
}

data "aws_ami" "al2023_x86_64" {
  count       = var.use_localstack ? 0 : 1
  most_recent = true
  owners      = ["137112412989"] # Amazon Official

  filter {
    name   = "name"
    values = ["al2023-ami-2023.*-kernel-6.1-x86_64"]
  }

  filter {
    name   = "virtualization-type"
    values = ["hvm"]
  }
}

resource "aws_key_pair" "deployer" {
  key_name   = "${var.project_name}-deployer-${var.environment}"
  public_key = var.ssh_public_key
}

# 1. Public Edge Node: Nginx Reverse Proxy + Linux NAT Instance + SSH Bastion + Node Exporter (t4g.nano ARM64, Amazon Linux 2023)
resource "aws_instance" "public_edge" {
  ami                         = var.use_localstack ? "ami-1e749f67" : data.aws_ami.al2023_arm64[0].id
  instance_type               = var.public_instance_type
  subnet_id                   = aws_subnet.public.id
  vpc_security_group_ids      = [aws_security_group.public_sg.id]
  key_name                    = aws_key_pair.deployer.key_name
  associate_public_ip_address = true

  # CRITICAL: Disable Source/Destination Check so this instance can forward NAT packets from the Private Subnet
  source_dest_check = false

  root_block_device {
    volume_type           = "gp3"
    volume_size           = 8
    encrypted             = true
    delete_on_termination = true
  }

  user_data = <<-EOF
    #!/bin/bash
    set -euxo pipefail

    dnf update -y

    # 1. Enable IPv4 packet forwarding for Linux NAT Gateway role
    cat << 'SYSCTL' > /etc/sysctl.d/99-nat.conf
    net.ipv4.ip_forward = 1
    SYSCTL
    sysctl --system

    # 2. Install iptables-services & configure NAT Masquerade for the VPC CIDR
    PRIMARY_IF=$(ip route show default | awk '/default/ {print $5; exit}')
    dnf install -y iptables-services
    iptables -t nat -A POSTROUTING -o "$PRIMARY_IF" -s ${var.vpc_cidr} -j MASQUERADE
    iptables -F FORWARD
    service iptables save
    systemctl enable --now iptables

    # 3. Install Nginx and Certbot
    dnf install -y nginx certbot python3-certbot-nginx
    systemctl enable --now nginx

    # 4. Install lightweight Prometheus Node Exporter binary (ARM64)
    cd /tmp
    curl -sSL https://github.com/prometheus/node_exporter/releases/download/v1.8.2/node_exporter-1.8.2.linux-arm64.tar.gz -o node_exporter.tar.gz
    tar xzf node_exporter.tar.gz
    mv node_exporter-1.8.2.linux-arm64/node_exporter /usr/local/bin/
    rm -rf node_exporter*

    cat << 'SERVICE' > /etc/systemd/system/node_exporter.service
    [Unit]
    Description=Prometheus Node Exporter
    After=network.target

    [Service]
    User=nobody
    ExecStart=/usr/local/bin/node_exporter
    Restart=always

    [Install]
    WantedBy=multi-user.target
    SERVICE

    systemctl daemon-reload
    systemctl enable --now node_exporter
  EOF

  tags = {
    Name = "${var.project_name}-public-edge-nat-${var.environment}"
    Role = "Edge-Nginx-NAT-Bastion"
  }
}

resource "aws_eip" "public_edge" {
  domain = "vpc"

  tags = {
    Name = "${var.project_name}-edge-eip-${var.environment}"
  }
}

resource "aws_eip_association" "public_edge" {
  instance_id   = aws_instance.public_edge.id
  allocation_id = aws_eip.public_edge.id
}

# 2. Private Core Node: Portfolio Docker Stack (/opt/Portfolio) + PostgreSQL 16 + Central Monitoring Hub (/opt/monitoring) (t3.small, Amazon Linux 2023)
resource "aws_instance" "private_core" {
  ami           = var.use_localstack ? "ami-1e749f67" : data.aws_ami.al2023_x86_64[0].id
  instance_type = var.private_instance_type

  subnet_id                   = aws_subnet.private.id
  vpc_security_group_ids      = [aws_security_group.private_sg.id]
  key_name                    = aws_key_pair.deployer.key_name
  iam_instance_profile        = aws_iam_instance_profile.private_ec2_profile.name
  associate_public_ip_address = false

  root_block_device {
    volume_type           = "gp3"
    volume_size           = var.private_root_volume_size_gb
    encrypted             = true
    delete_on_termination = true
  }

  user_data = <<-EOF
    #!/bin/bash
    set -euxo pipefail

    # 1. Create 2GB Swapfile using dd (compatible with Amazon Linux 2023 XFS root filesystem)
    if [ ! -f /swapfile ]; then
      dd if=/dev/zero of=/swapfile bs=128M count=16
      chmod 600 /swapfile
      mkswap /swapfile
      swapon /swapfile
      echo '/swapfile swap swap defaults 0 0' >> /etc/fstab
    fi

    # 2. Wait for Public Edge NAT route to become active before running dnf
    for i in $(seq 1 30); do
      if curl -sSf --max-time 5 https://aws.amazon.com >/dev/null 2>&1; then
        break
      fi
      sleep 5
    done

    # 3. Install Git & Docker Engine (omit 'curl' to avoid conflict with pre-installed curl-minimal on AL2023)
    dnf update -y
    dnf install -y git wget tar docker
    systemctl enable --now docker
    usermod -aG docker ec2-user

    # 4. Install Docker Compose v2 & Buildx CLI Plugins
    mkdir -p /usr/local/lib/docker/cli-plugins /usr/libexec/docker/cli-plugins
    curl -SL "https://github.com/docker/compose/releases/latest/download/docker-compose-linux-$(uname -m)" \
      -o /usr/local/lib/docker/cli-plugins/docker-compose
    chmod +x /usr/local/lib/docker/cli-plugins/docker-compose
    cp /usr/local/lib/docker/cli-plugins/docker-compose /usr/libexec/docker/cli-plugins/

    BUILDX_VERSION=$(curl -s https://api.github.com/repos/docker/buildx/releases/latest | grep '"tag_name":' | sed -E 's/.*"([^"]+)".*/\1/')
    curl -SL "https://github.com/docker/buildx/releases/download/$${BUILDX_VERSION}/buildx-$${BUILDX_VERSION}.linux-amd64" \
      -o /usr/local/lib/docker/cli-plugins/docker-buildx
    chmod +x /usr/local/lib/docker/cli-plugins/docker-buildx
    cp /usr/local/lib/docker/cli-plugins/docker-buildx /usr/libexec/docker/cli-plugins/

    # 5. Prepare /opt/Portfolio, /opt/monitoring, and shared monitoring_net Docker network
    mkdir -p /opt/Portfolio /opt/monitoring
    chown -R ec2-user:ec2-user /opt/Portfolio /opt/monitoring
    docker network create monitoring_net || true
  EOF

  depends_on = [
    aws_route_table_association.private,
    aws_eip_association.public_edge
  ]

  tags = {
    Name = "${var.project_name}-private-core-${var.environment}"
    Role = "Portfolio-App-DB-Central-Monitoring"
  }
}
