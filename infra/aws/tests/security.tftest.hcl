mock_provider "aws" {
  mock_data "aws_caller_identity" {
    defaults = { account_id = "123456789012" }
  }
  mock_resource "aws_db_instance" {
    defaults = { master_user_secret = [{ secret_arn = "arn:aws:secretsmanager:us-east-1:123456789012:secret:mock" }] }
  }
}
variables {
  region          = "us-east-1"
  repository      = "qx"
  digest          = "sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
  public_subnets  = ["subnet-12345678", "subnet-12345679"]
  private_subnets = ["subnet-12345680", "subnet-12345681"]
  vpc_id          = "vpc-12345678"
  certificate_arn = "arn:aws:acm:us-east-1:123456789012:certificate/12345678-1234-1234-1234-123456789012"
  client_cidrs    = ["192.0.2.0/24"]
}
run "secure_defaults" {
  command = plan
  assert {
    condition     = aws_db_instance.db.storage_encrypted && !aws_db_instance.db.publicly_accessible && aws_db_instance.db.deletion_protection && aws_db_instance.db.iam_database_authentication_enabled && aws_db_instance.db.manage_master_user_password
    error_message = "Database protections required"
  }
  assert {
    condition     = alltrue([for s in aws_ecs_service.service : s.desired_count == 0 && !s.network_configuration[0].assign_public_ip]) && aws_lb_listener.tls.protocol == "HTTPS" && aws_lb_target_group.api.protocol == "HTTPS"
    error_message = "Private services must wait for migration and require HTTPS"
  }
  assert {
    condition     = aws_sqs_queue.jobs.sqs_managed_sse_enabled && aws_sqs_queue.dead.sqs_managed_sse_enabled && aws_s3_bucket_public_access_block.private.restrict_public_buckets
    error_message = "Storage protections required"
  }
}
run "reject_public" {
  command = plan
  variables { client_cidrs = ["0.0.0.0/0"] }
  expect_failures = [var.client_cidrs]
}
