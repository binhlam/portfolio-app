data "aws_ami" "ubuntu_arm64" {
  count       = var.use_localstack ? 0 : 1
  most_recent = true
  owners      = ["099720109477"] # Canonical

  filter {
    name   = "name"
    values = ["ubuntu/images/hvm-ssd-gp3/ubuntu-noble-24.04-arm64-server-*"]
  }

  filter {
    name   = "virtualization-type"
    values = ["hvm"]
  }
}

data "aws_ami" "ubuntu_amd64" {
  count       = var.use_localstack ? 0 : 1
  most_recent = true
  owners      = ["099720109477"] # Canonical

  filter {
    name   = "name"
    values = ["ubuntu/images/hvm-ssd-gp3/ubuntu-noble-24.04-amd64-server-*"]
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

# 1. Public Edge Node: Nginx Reverse Proxy + Linux NAT Instance + SSH Bastion (t4g.nano ARM64)
resource "aws_instance" "public_edge" {
  ami                         = var.use_localstack ? "ami-1e749f67" : data.aws_ami.ubuntu_arm64[0].id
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

    # 1. Enable IPv4 packet forwarding for Linux NAT Gateway role
    cat << 'SYSCTL' > /etc/sysctl.d/99-nat.conf
    net.ipv4.ip_forward = 1
    SYSCTL
    sysctl --system

    # 2. Configure iptables MASQUERADE on primary interface
    PRIMARY_IF=$(ip route show default | awk '/default/ {print $5; exit}')
    iptables -t nat -A POSTROUTING -o "$PRIMARY_IF" -s ${var.private_subnet_cidr} -j MASQUERADE
    iptables -F FORWARD

    # 3. Install Nginx, Certbot, and persistent iptables rules
    export DEBIAN_FRONTEND=noninteractive
    apt-get update -y
    apt-get install -y nginx certbot python3-certbot-nginx iptables-persistent
    netfilter-persistent save
    systemctl enable --now nginx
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

# 2. Private Core Node: Portfolio Docker Stack (Frontend + Backend + PostgreSQL 16) + Central Monitoring Hub (t3.small)
resource "aws_instance" "private_core" {
  ami           = var.use_localstack ? "ami-1e749f67" : data.aws_ami.ubuntu_amd64[0].id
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

    # 1. Create 2GB Swapfile to protect 2GB physical RAM during Docker builds
    if [ ! -f /swapfile ]; then
      fallocate -l 2G /swapfile
      chmod 600 /swapfile
      mkswap /swapfile
      swapon /swapfile
      echo '/swapfile none swap sw 0 0' >> /etc/fstab
      sysctl vm.swappiness=10
      echo 'vm.swappiness=10' >> /etc/sysctl.conf
    fi

    # 2. Wait for Public Edge NAT route to become active before running apt-get
    for i in $(seq 1 30); do
      if curl -sSf --max-time 5 https://archive.ubuntu.com >/dev/null 2>&1; then
        break
      fi
      sleep 5
    done

    # 3. Install Docker Engine & Docker Compose plugin
    export DEBIAN_FRONTEND=noninteractive
    apt-get update -y
    apt-get install -y ca-certificates curl gnupg git
    curl -fsSL https://get.docker.com | sh
    usermod -aG docker ubuntu
    systemctl enable --now docker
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
