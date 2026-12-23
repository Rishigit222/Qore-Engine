terraform {
  required_version = ">= 1.10, < 2.0"
  required_providers {
    aws = { source = "hashicorp/aws", version = "= 5.100.0" }
  }
}
provider "aws" {
  region = var.region
  default_tags { tags = { Project = "QX", Environment = "production" } }
}
variable "region" { type = string }
variable "vpc_id" { type = string }
variable "public_subnets" { type = list(string) }
variable "private_subnets" { type = list(string) }
variable "certificate_arn" { type = string }
variable "client_cidrs" {
  type = list(string)
  validation {
    condition     = length(var.client_cidrs) > 0 && alltrue([for c in var.client_cidrs : can(cidrnetmask(c)) && !endswith(c, "/0")])
    error_message = "Restrict ingress to approved IPv4 ranges."
  }
}
variable "repository" {
  type = string
  validation {
    condition     = can(regex("^[a-z0-9][a-z0-9/_.-]+$", var.repository))
    error_message = "Use the exact ECR repository name."
  }
}
variable "digest" {
  type = string
  validation {
    condition     = can(regex("^sha256:[a-f0-9]{64}$", var.digest))
    error_message = "Supply a SHA256 image digest."
  }
}
variable "activate" {
  type    = bool
  default = false
}
data "aws_caller_identity" "current" {}
locals {
  account  = data.aws_caller_identity.current.account_id
  services = toset(["api", "worker"])
  tasks    = toset(["api", "worker", "migrate"])
}
resource "aws_security_group" "sg" {
  for_each    = toset(["edge", "tasks", "db"])
  vpc_id      = var.vpc_id
  name_prefix = "qx-${each.key}-"
}
resource "aws_security_group_rule" "clients" {
  type              = "ingress"
  security_group_id = aws_security_group.sg["edge"].id
  cidr_blocks       = var.client_cidrs
  protocol          = "tcp"
  from_port         = 443
  to_port           = 443
}
resource "aws_security_group_rule" "links" {
  for_each = {
    edge_out = ["edge", "tasks", "egress", 8443]
    api_in   = ["tasks", "edge", "ingress", 8443]
    db_out   = ["tasks", "db", "egress", 5432]
    db_in    = ["db", "tasks", "ingress", 5432]
  }
  type                     = each.value[2]
  security_group_id        = aws_security_group.sg[each.value[0]].id
  source_security_group_id = aws_security_group.sg[each.value[1]].id
  protocol                 = "tcp"
  from_port                = each.value[3]
  to_port                  = each.value[3]
}
resource "aws_security_group_rule" "aws_https" {
  type              = "egress"
  security_group_id = aws_security_group.sg["tasks"].id
  cidr_blocks       = ["0.0.0.0/0"]
  protocol          = "tcp"
  from_port         = 443
  to_port           = 443
}
resource "aws_lb" "edge" {
  subnets                    = var.public_subnets
  security_groups            = [aws_security_group.sg["edge"].id]
  drop_invalid_header_fields = true
  enable_deletion_protection = true
}
resource "aws_lb_target_group" "api" {
  vpc_id      = var.vpc_id
  protocol    = "HTTPS"
  port        = 8443
  target_type = "ip"
  health_check {
    protocol = "HTTPS"
    path     = "/ready"
  }
}
resource "aws_lb_listener" "tls" {
  load_balancer_arn = aws_lb.edge.arn
  port              = 443
  protocol          = "HTTPS"
  ssl_policy        = "ELBSecurityPolicy-TLS13-1-2-2021-06"
  certificate_arn   = var.certificate_arn
  default_action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.api.arn
  }
}
resource "aws_db_subnet_group" "private" { subnet_ids = var.private_subnets }
resource "aws_db_instance" "db" {
  identifier                          = "qx-production"
  db_name                             = "qx"
  engine                              = "postgres"
  engine_version                      = "16"
  instance_class                      = "db.t4g.medium"
  allocated_storage                   = 50
  storage_type                        = "gp3"
  storage_encrypted                   = true
  multi_az                            = true
  publicly_accessible                 = false
  db_subnet_group_name                = aws_db_subnet_group.private.name
  vpc_security_group_ids              = [aws_security_group.sg["db"].id]
  username                            = "qx_owner"
  manage_master_user_password         = true
  iam_database_authentication_enabled = true
  backup_retention_period             = 14
  deletion_protection                 = true
  final_snapshot_identifier           = "qx-production-final"
}
resource "aws_sqs_queue" "dead" {
  sqs_managed_sse_enabled   = true
  message_retention_seconds = 1209600
}
resource "aws_sqs_queue" "jobs" {
  sqs_managed_sse_enabled    = true
  visibility_timeout_seconds = 90
  redrive_policy             = jsonencode({ deadLetterTargetArn = aws_sqs_queue.dead.arn, maxReceiveCount = 5 })
}
resource "aws_s3_bucket" "artifacts" { bucket_prefix = "qx-production-" }
resource "aws_s3_bucket_public_access_block" "private" {
  bucket                  = aws_s3_bucket.artifacts.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}
resource "aws_s3_bucket_versioning" "history" {
  bucket = aws_s3_bucket.artifacts.id
  versioning_configuration { status = "Enabled" }
}
resource "aws_s3_bucket_server_side_encryption_configuration" "encrypted" {
  bucket = aws_s3_bucket.artifacts.id
  rule {
    apply_server_side_encryption_by_default { sse_algorithm = "AES256" }
  }
}
locals {
  secure = { Effect = "Deny", Principal = "*", Condition = { Bool = { "aws:SecureTransport" = "false" } } }
}
resource "aws_s3_bucket_policy" "tls" {
  bucket = aws_s3_bucket.artifacts.id
  policy = jsonencode({ Version = "2012-10-17", Statement = [merge(local.secure, { Action = "s3:*", Resource = [aws_s3_bucket.artifacts.arn, "${aws_s3_bucket.artifacts.arn}/*"] })] })
}
resource "aws_sqs_queue_policy" "tls" {
  for_each  = { jobs = aws_sqs_queue.jobs, dead = aws_sqs_queue.dead }
  queue_url = each.value.url
  policy    = jsonencode({ Version = "2012-10-17", Statement = [merge(local.secure, { Action = "sqs:*", Resource = each.value.arn })] })
}
