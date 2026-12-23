resource "aws_ecs_cluster" "qx" { name = "qx-production" }
resource "aws_cloudwatch_log_group" "logs" {
  for_each          = local.tasks
  name              = "/qx/production/${each.key}"
  retention_in_days = 90
}
resource "aws_cloudwatch_metric_alarm" "dead" {
  alarm_name          = "qx-dead-letters"
  namespace           = "AWS/SQS"
  metric_name         = "ApproximateNumberOfMessagesVisible"
  dimensions          = { QueueName = aws_sqs_queue.dead.name }
  comparison_operator = "GreaterThanThreshold"
  threshold           = 0
  period              = 60
  evaluation_periods  = 1
  statistic           = "Maximum"
  treat_missing_data  = "notBreaching"
}
locals {
  trust  = jsonencode({ Version = "2012-10-17", Statement = [{ Effect = "Allow", Principal = { Service = "ecs-tasks.amazonaws.com" }, Action = "sts:AssumeRole", Condition = { StringEquals = { "aws:SourceAccount" = local.account } } }] })
  secret = aws_db_instance.db.master_user_secret[0].secret_arn
}
resource "aws_iam_role" "execution" {
  for_each           = local.tasks
  assume_role_policy = local.trust
}
resource "aws_iam_role_policy" "execution" {
  for_each = local.tasks
  role     = aws_iam_role.execution[each.key].id
  policy = jsonencode({ Version = "2012-10-17", Statement = concat([
    { Effect = "Allow", Action = ["ecr:GetAuthorizationToken"], Resource = "*" },
    { Effect = "Allow", Action = ["ecr:BatchCheckLayerAvailability", "ecr:GetDownloadUrlForLayer", "ecr:BatchGetImage"], Resource = "arn:aws:ecr:${var.region}:${local.account}:repository/${var.repository}" },
    { Effect = "Allow", Action = ["logs:CreateLogStream", "logs:PutLogEvents"], Resource = "${aws_cloudwatch_log_group.logs[each.key].arn}:*" }
  ], each.key == "migrate" ? [{ Effect = "Allow", Action = ["secretsmanager:GetSecretValue"], Resource = local.secret }] : []) })
}
resource "aws_iam_role" "runtime" {
  for_each           = local.services
  assume_role_policy = local.trust
}
resource "aws_iam_role_policy" "runtime" {
  for_each = local.services
  role     = aws_iam_role.runtime[each.key].id
  policy = jsonencode({ Version = "2012-10-17", Statement = [
    { Effect = "Allow", Action = ["rds-db:connect"], Resource = "arn:aws:rds-db:${var.region}:${local.account}:dbuser:${aws_db_instance.db.resource_id}/qx_${each.key}" },
    { Effect = "Allow", Action = each.key == "api" ? ["sqs:SendMessage"] : ["sqs:ReceiveMessage", "sqs:DeleteMessage"], Resource = aws_sqs_queue.jobs.arn }
  ] })
}
locals {
  commands = {
    api     = ["/bin/sh", "-ec", "umask 077; openssl req -x509 -newkey rsa:2048 -nodes -days 365 -subj /CN=qx.internal -keyout /scratch/key.pem -out /scratch/server.pem; exec qx-serve --host 0.0.0.0 --port 8443"]
    worker  = ["qx-worker"]
    migrate = ["python", "-m", "app.database.bootstrap"]
  }
  common = {
    HOME                 = "/scratch"
    TMPDIR               = "/scratch"
    QX_ENVIRONMENT       = "production"
    QX_TELEMETRY_ENABLED = "true"
    QX_DB_SSLMODE        = "verify-full"
    QX_DB_SSLROOTCERT    = "/etc/qx/rds.pem"
    QX_DB_HOST           = aws_db_instance.db.address
    QX_DB_NAME           = "qx"
    QX_QUEUE_BACKEND     = "sqs"
    QX_QUEUE_REGION      = var.region
    QX_SQS_URL           = aws_sqs_queue.jobs.url
  }
  settings = {
    migrate = { QX_DB_USER = "qx_owner", QX_DB_STATEMENT_TIMEOUT_MS = "30000" }
    api     = { QX_DB_USER = "qx_api", QX_DB_IAM_REGION = var.region, QX_TLS_CERT = "/scratch/server.pem", QX_TLS_KEY = "/scratch/key.pem" }
    worker  = { QX_DB_USER = "qx_worker", QX_DB_IAM_REGION = var.region }
  }
}
resource "aws_ecs_task_definition" "task" {
  for_each                 = local.tasks
  family                   = "qx-${each.key}"
  network_mode             = "awsvpc"
  requires_compatibilities = ["FARGATE"]
  cpu                      = "1024"
  memory                   = "3072"
  execution_role_arn       = aws_iam_role.execution[each.key].arn
  task_role_arn            = each.key == "migrate" ? null : aws_iam_role.runtime[each.key].arn
  volume { name = "scratch" }
  container_definitions = jsonencode([{
    name                   = each.key
    image                  = "${local.account}.dkr.ecr.${var.region}.amazonaws.com/${var.repository}@${var.digest}"
    essential              = true
    user                   = "10001:10001"
    readonlyRootFilesystem = true
    mountPoints            = [{ sourceVolume = "scratch", containerPath = "/scratch", readOnly = false }]
    command                = local.commands[each.key]
    portMappings           = each.key == "api" ? [{ containerPort = 8443 }] : []
    environment            = [for k, v in merge(local.common, local.settings[each.key]) : { name = k, value = v }]
    secrets                = each.key == "migrate" ? [{ name = "QX_DB_PASSWORD", valueFrom = "${local.secret}:password::" }] : []
    logConfiguration       = { logDriver = "awslogs", options = { "awslogs-group" = aws_cloudwatch_log_group.logs[each.key].name, "awslogs-region" = var.region, "awslogs-stream-prefix" = "qx" } }
  }])
}
resource "aws_ecs_service" "service" {
  for_each        = local.services
  name            = "qx-${each.key}"
  cluster         = aws_ecs_cluster.qx.id
  task_definition = aws_ecs_task_definition.task[each.key].arn
  desired_count   = var.activate ? 2 : 0
  launch_type     = "FARGATE"
  network_configuration {
    assign_public_ip = false
    subnets          = var.private_subnets
    security_groups  = [aws_security_group.sg["tasks"].id]
  }
  dynamic "load_balancer" {
    for_each = each.key == "api" ? [1] : []
    content {
      target_group_arn = aws_lb_target_group.api.arn
      container_name   = "api"
      container_port   = 8443
    }
  }
  deployment_circuit_breaker {
    enable   = true
    rollback = true
  }
  depends_on = [aws_lb_listener.tls, aws_iam_role_policy.execution, aws_iam_role_policy.runtime, aws_security_group_rule.links]
}
output "migration" {
  value = { cluster = aws_ecs_cluster.qx.arn, task = aws_ecs_task_definition.task["migrate"].arn, security_group = aws_security_group.sg["tasks"].id, subnets = var.private_subnets }
}
output "endpoint" { value = aws_lb.edge.dns_name }
