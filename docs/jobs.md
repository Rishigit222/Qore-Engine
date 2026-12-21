# Phase 9 · Execution orchestrator

## Start locally

From backend, set the PostgreSQL environment variables described in the
[backend README](../backend/README.md). Run `docker compose up --build`.
The local stack adds Redis with append-only persistence and a worker.
Redis has no published port. For separate processes, run the following
with identical database, queue, tenant and solver settings in both shells.

```sh
uv sync --locked
uv run alembic upgrade head
uv run qx-worker
# In a second terminal
uv run qx-serve
```

The default QX_QUEUE_BACKEND is redis. QX_REDIS_URL defaults to
redis://127.0.0.1:6379/0 outside Compose. Use a dedicated queue per
deployment and tenant pin. Keep credentials in environment secrets. Use
an authenticated TLS endpoint for remote Redis. Revision 0009_jobs
links each job to its owner's reviewed digest and any resulting execution.
Downgrade removes job history and deduplication keys. Drain workers first.

## Submit, monitor and cancel

[Sign in](auth.md), create a problem and [confirm](compiler.md) the exact
document. Both compute endpoints now return HTTP 202 instead of an inline
execution. All three submission paths use the same job store.

| Route | Contract |
| --- | --- |
| POST /api/v1/jobs | Required problem_id and solver_id. Quantum solvers also accept options. |
| POST /api/v1/compute/classical | Existing placement input. Defaults to ortools-cp-sat. |
| POST /api/v1/compute/quantum | Existing graph input. Defaults to pennylane-qaoa. |
| GET /api/v1/jobs | Newest first. limit defaults to 25, maximum 100. offset defaults to 0. |
| GET /api/v1/jobs/{id} | Current status, attempts, timestamps, effective limit, reason and execution_id. |
| POST /api/v1/jobs/{id}/cancel | Cancel a queued job or discard a running local result. |
| GET /api/v1/executions/{id} | Read the original typed solver result when execution_id is present. |

All submission paths accept an optional decision_id for [experiment memory](experiments.md).
Reuse that same value on retries. Use a unique key per intended run. Keep the same key and payload across
network retries. Keys are scoped to a tenant and user across all three
submission routes. Supply 1–128 letters, digits, dots, underscores, colons
or hyphens. A key is mandatory for braket. Without a key, every local
submission creates a fresh job.

```sh
curl -i -b "$COOKIE_JAR" -H "X-QX-CSRF: $CSRF" \
  -H "Idempotency-Key: $REQUEST_KEY" -H 'Content-Type: application/json' \
  -d "{\"problem_id\":\"$PROBLEM_ID\",\"solver_id\":\"ortools-cp-sat\"}" \
  "$BASE_URL/api/v1/jobs"
# Copy job_id from the response or use its Location header.
curl -b "$COOKIE_JAR" "$BASE_URL/api/v1/jobs/$JOB_ID"
# Optional cancellation
curl -X POST -b "$COOKIE_JAR" -H "X-QX-CSRF: $CSRF" \
  "$BASE_URL/api/v1/jobs/$JOB_ID/cancel"
```

Every POST requires CSRF protection. Missing login returns 401. Policy or CSRF
denial returns 403. Unknown and other-account jobs return 404. Unconfirmed
input, key conflicts and invalid cancellation transitions return 409. Invalid
input returns 422. Disabled solvers and broker errors return 503. A failed
publish can leave a durable QUEUED row. Retry with the same key to resume
dispatch. A successful replay returns the same job and its current state.

## State and delivery guarantees

- QUEUED work expires after one hour. PostgreSQL row locks allow one worker
  to claim RUNNING. Messages contain tenant, user and job UUIDs only.
  Workers reload the confirmed input and recheck budgets and solver access.
- The solver allowance is the smaller of the confirmed limit and 60 seconds.
  A lost RUNNING worker times out after this limit plus ten seconds of
  cleanup grace. Expiration is applied on access or delivery. A blocking
  native call can outlive a cooperative deadline.
- COMPLETED means the solver finished. Inspect result.status and verified
  before using an assignment. Infeasible or unknown results can complete.
  FAILED and TIMEOUT can include an execution for diagnosis. The result and
  final job link commit together.
- CANCELLED is idempotent. Cancellation of running local work suppresses
  publication of the result. It does not interrupt a native solver call.
  A running paid job cannot be cancelled through this API.
- Redis uses an atomic sorted-set lease. SQS uses visibility timeout.
  Both allow redelivery after 90 seconds. Acknowledge after processing.
  Duplicate deliveries cannot restart an already claimed run. Only classical
  capacity failures before solver invocation retry, up to three total attempts.
  Jobs that lose their worker after claim expire instead of being re-executed.
- [Hardware permissions and fee caps](quantum.md) still apply. Braket
  receives the job UUID as clientToken. An uncertain submission is never
  automatically repeated. Check AWS before using a new key. A remote task
  can continue and incur fees after a worker timeout. An accepted queue
  message lost after acknowledgement by the broker needs operator recovery.

## AWS adapters and tests

Set QX_QUEUE_BACKEND=sqs with QX_QUEUE_REGION and QX_SQS_URL for a dedicated
standard SQS queue. The producer needs SendMessage, and the worker needs
ReceiveMessage and DeleteMessage. Use an IAM role and a dead-letter queue.

For QX_QUEUE_BACKEND=step_functions also supply QX_STATE_MACHINE_ARN. Use a
Standard workflow with permission to send to the same SQS queue. Replace
the QueueUrl substitution in [the example](../backend/examples/dispatch.asl.json)
when deploying. The API starts the workflow with the job UUID as its name.
The workflow dispatches to SQS. The worker handles execution and PostgreSQL
remains authoritative. Monitor workflow failures separately. No AWS resources
are created by QX.

The mock backend is a local/test-only in-process transport for tests that
call app.worker.once in the same process. It has no persistence or separate
worker support. The PostgreSQL suite uses it when TEST_REDIS_URL is absent.
For real queue tests, set TEST_REDIS_URL to a disposable instance at
redis://127.0.0.1:PORT/15 and TEST_DATABASE_URL to a disposable loopback
PostgreSQL database ending in _test. CI provisions both. AWS calls use stubs.
