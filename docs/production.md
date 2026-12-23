# Phase 12 operations

## Upgrade and identity

Back up PostgreSQL, drain workers and stop older replicas. Review existing
accounts before migration. From backend, run `uv run alembic upgrade head`
as the database owner. On dedicated RDS use the migration task below instead.
Revision 0012_security preserves existing users as operators and adds
tenant-scoped counters, audit records and job reservations. Old paid jobs
without reservations fail closed. A downgrade drops security history.
Restore a tested backup if rollback is required.

Provision users through [the offline CLI](auth.md) from a restricted operator
environment. The API cannot provision users under the RDS grants. Review
role assignments periodically and deactivate departed users. Viewer permits
authenticated reads and logout. Operator also permits ordinary writes and
local compute. Admin adds paid Braket submissions and the two tenant-wide
[admin endpoints](backend-api.md#administration). Roles do not override
tenant or per-user resource filters. Workers check active status and role
again at claim. Revocation cannot recall an already submitted hardware task.

## Limits, evidence and costs

PostgreSQL serializes reservations across replicas. Synchronize clocks.
Fixed UTC minute limits default to 10 login attempts per username and tenant,
ten times that across a tenant, and 600 authenticated requests per user.
Adjust QX_LOGIN_PER_MINUTE and QX_REQUESTS_PER_MINUTE. Anonymous traffic
can rotate tenant IDs. Restrict ingress and enforce upstream per-source
limits before widening access. Set retention and archive policies for
audit and stale counter rows according to organizational requirements.

The audit trail records provisioning, login outcomes, logout, authorization
of writes and admin reads, denials and selected job events. Authorization
does not imply successful completion. Correlate references with request IDs
or job IDs. Payloads, cookies and passwords are excluded. Runtime grants
prevent audit modification and deletion. Database owners remain trusted.

Usage reports count authenticated requests admitted by the limiter, distinct
job submissions and persisted executions started today with measured duration.
QX_DAILY_CAP_MICROUSD is a shared per-tenant UTC daily reservation ceiling
in millionths of a US dollar. Production requires a positive ceiling for paid
providers. Set QX_BEDROCK_REQUEST_MICROUSD to a conservative bound covering
the whole request including repair. A dependency reserves before invocation,
so rejected inputs can consume quota. Braket additionally enforces its
[task limits](quantum.md) and reserves the configured quote once per new job.
No automatic refunds on failure or cancellation. The local fallback uses
QX_BRAKET_CAP_MICROUSD. Reservations are estimates, exclude hosting charges
and cannot guarantee the final AWS bill. Reconcile pricing and configure
AWS billing alerts separately. Both paid integrations are disabled in Terraform.

## Reviewed AWS rollout

The Terraform root is infra/aws. Planning and applying require separate
operator review. Applying creates billable resources even with activate=false.
CI runs checks without deploying infrastructure.

1. Use a dedicated environment, Terraform 1.12.2 on Linux amd64,
   restricted short-lived operator credentials and an encrypted,
   versioned remote state backend with locking. Configure the backend before
   any real deployment. Never commit state, plans, credentials or variable files.
2. Build backend/Dockerfile from the backend directory for linux/amd64.
   Scan and publish to private ECR. Supply region, repository (name only),
   digest (sha256), vpc_id, public_subnets and private_subnets spanning at
   least two AZs, certificate_arn (ACM) and narrow client_cidrs. Provide
   VPC DNS, private AWS endpoints or controlled NAT for ECR, S3, SQS,
   CloudWatch Logs and Secrets Manager. Task egress allows HTTPS and database
   traffic. Restrict outbound destinations at the network boundary.
3. Run `terraform fmt -check -recursive`, `terraform init`, `terraform validate`
   and `terraform test` (mock AWS provider). Review a real plan with activate
   false. After authorized apply, use the migration output to run exactly one
   Fargate migration task on those private subnets with no public IP. Require
   a zero exit code. Only this execution role can retrieve the RDS-managed
   password. Restrict RunTask, PassRole and task overrides to trusted operators.
   The bootstrap assumes a dedicated fresh database with no preexisting
   untrusted qx_api or qx_worker roles. It upgrades Alembic and grants
   table and column permissions. Runtime roles generate fresh RDS IAM tokens
   on physical connections. Verify the pinned RDS trust bundle before upgrades.
4. Provision a tenant admin securely. Review a second plan with activate=true.
   Verify target health, DNS pointing to the ALB, HTTPS, session protection,
   job delivery and audit isolation in staging before releasing traffic.
   The ALB uses ACM and re-encrypts traffic to task-local certificates.
   ALB does not authenticate target certificates. Security groups restrict
   target ingress. Rotate tasks before the one-year certificates expire.
   For independent deployments use QX_TLS_CERT and QX_TLS_KEY with qx-serve,
   QX_DB_SSLMODE=verify-full, QX_DB_SSLROOTCERT and exactly one of
   QX_DB_IAM_REGION or QX_DB_PASSWORD. Use rediss or HTTPS SQS.
5. Verify encrypted Multi-AZ RDS backups and test restores. Review SQS dead
   letters before redrive, especially paid work. Connect the dead-letter
   alarm to the organization's notification channel. S3 is private, encrypted
   and versioned. No runtime artifact or customer infrastructure permissions
   are granted. Any future inventory integration must be separately reviewed
   and limited to explicit read-only actions.

QX_TELEMETRY_ENABLED=true enables local OpenTelemetry HTTP and worker spans.
CloudWatch ingests JSON Embedded Metric Format through awslogs with 90-day
log retention. Monitor QX/Application Latency (ms) and Errors by Operation
(http or worker.delivery). Errors count HTTP 5xx or span exceptions. Consult
job records for solver outcomes. Trace IDs are local to each operation.
No cross-service trace propagation or external collector is required.
