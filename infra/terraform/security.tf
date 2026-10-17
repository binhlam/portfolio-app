resource "aws_security_group" "public_sg" {
  name        = "${var.project_name}-public-sg-${var.environment}"
  description = "Security group for Public Edge Proxy (Nginx), Linux NAT Instance, and SSH Bastion"
  vpc_id      = aws_vpc.main.id

  ingress {
    description = "HTTP from Internet (Lets Encrypt ACME + HTTPS redirect)"
    from_port   = 80
    to_port     = 80
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }


  ingress {
    description = "HTTPS from Internet (yourdomain.dev + grafana.yourdomain.dev)"
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  ingress {
    description = "SSH Bastion access (Admin IP / GitHub Actions ProxyJump)"
    from_port   = 22
    to_port     = 22
    protocol    = "tcp"
    cidr_blocks = [var.admin_ip_cidr]
  }

  ingress {
    description = "Allow all outbound NAT traffic originating from Private Subnet"
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = [var.private_subnet_cidr]
  }

  egress {
    description = "Allow all outbound internet traffic"
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = {
    Name = "${var.project_name}-public-sg-${var.environment}"
  }
}

resource "aws_security_group" "private_sg" {
  name        = "${var.project_name}-private-sg-${var.environment}"
  description = "Security group for Private Core App, PostgreSQL 16, and Central Monitoring Hub"
  vpc_id      = aws_vpc.main.id

  ingress {
    description     = "Portfolio Frontend HTTP from Public Edge Nginx Proxy"
    from_port       = 80
    to_port         = 80
    protocol        = "tcp"
    security_groups = [aws_security_group.public_sg.id]
  }

  ingress {
    description     = "Portfolio FastAPI Backend from Public Edge Nginx Proxy"
    from_port       = 8000
    to_port         = 8000
    protocol        = "tcp"
    security_groups = [aws_security_group.public_sg.id]
  }

  ingress {
    description     = "Central Grafana Monitoring Hub (grafana.yourdomain.dev) from Public Edge Nginx Proxy"
    from_port       = 3000
    to_port         = 3000
    protocol        = "tcp"
    security_groups = [aws_security_group.public_sg.id]
  }

  ingress {
    description     = "SSH ProxyJump & DBeaver Local Port-Forwarding Tunnel from Public Bastion"
    from_port       = 22
    to_port         = 22
    protocol        = "tcp"
    security_groups = [aws_security_group.public_sg.id]
  }

  egress {
    description = "Outbound traffic to Internet via Public Linux NAT Instance"
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = {
    Name = "${var.project_name}-private-sg-${var.environment}"
  }
}
