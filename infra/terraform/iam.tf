resource "aws_iam_role" "private_ec2_role" {
  name = "${var.project_name}-private-ec2-role-${var.environment}"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Principal = {
          Service = "ec2.amazonaws.com"
        }
        Action = "sts:AssumeRole"
      }
    ]
  })
}

resource "aws_iam_role_policy_attachment" "cloudwatch_agent" {
  role       = aws_iam_role.private_ec2_role.name
  policy_arn = "arn:aws:iam::aws:policy/CloudWatchAgentServerPolicy"
}

resource "aws_iam_role_policy" "s3_media_access" {
  name = "${var.project_name}-s3-media-rw-${var.environment}"
  role = aws_iam_role.private_ec2_role.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "AllowListMediaBucket"
        Effect = "Allow"
        Action = ["s3:ListBucket"]
        Resource = [
          aws_s3_bucket.media.arn
        ]
      },
      {
        Sid    = "AllowReadWriteMediaObjects"
        Effect = "Allow"
        Action = [
          "s3:GetObject",
          "s3:PutObject",
          "s3:DeleteObject"
        ]
        Resource = [
          "${aws_s3_bucket.media.arn}/*"
        ]
      }
    ]
  })
}

resource "aws_iam_instance_profile" "private_ec2_profile" {
  name = "${var.project_name}-private-ec2-profile-${var.environment}"
  role = aws_iam_role.private_ec2_role.name
}

resource "aws_cloudwatch_log_group" "portfolio_backend" {
  name              = "/${var.project_name}/${var.environment}/backend"
  retention_in_days = 14
}

resource "aws_cloudwatch_log_group" "portfolio_db" {
  name              = "/${var.project_name}/${var.environment}/postgresql"
  retention_in_days = 14
}
