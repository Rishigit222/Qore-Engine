# Phase 11 · Experiment memory

Run `uv sync --locked` and `uv run alembic upgrade head` in backend before
starting the API and workers. Revision 0011_memory follows 0009_jobs directly.
Phase 10 evaluations are stateless. This migration adds qx_decisions,
qx_learning_grants and an optional job-to-decision foreign key. Existing jobs,
executions and benchmark records are readable without a backfill. Predictions
made before this release were never stored and cannot be recovered.

## Link a recommendation to a run

[Sign in](auth.md) and [confirm](compiler.md) a saved problem. Send
POST /api/v1/router/decide with the problem_id. Keep the returned decision_id,
including when the router makes no recommendation. The stored decision includes
the reviewed digest, rule and model versions, selected solver, alternatives,
exclusions, estimates, uncertainty and effective quantum options.

For an eligible solver, send POST /api/v1/jobs or either compute endpoint
with the session cookie, X-QX-CSRF and a fresh Idempotency-Key. Substitute
the actual identifiers and solver.

```json
{
  "problem_id": "00000000-0000-4000-8000-000000000001",
  "decision_id": "00000000-0000-4000-8000-000000000002",
  "solver_id": "ortools-cp-sat"
}
```

The job may use the selected solver or a listed alternative. A different
problem, digest, unlisted solver or changed quantum options returns 409.
Use the same effective options for quantum runs, including the seed.
The worker rechecks the saved link, permissions and budgets. A decision
never authorizes a paid run. A job without decision_id has no prediction
attribution. Idempotent retries must preserve the link.

## Account history

The four GET endpoints require a valid session. They use the authenticated
tenant and user, including for aggregates. An inaccessible experiment or
decision returns 404. A learning grant never grants read access.

```sh
curl -b "$COOKIE_JAR" "$BASE_URL/api/v1/experiments?kind=job&limit=25&offset=0"
curl -b "$COOKIE_JAR" "$BASE_URL/api/v1/experiments/$JOB_ID"
curl -b "$COOKIE_JAR" "$BASE_URL/api/v1/analytics/routing"
curl -b "$COOKIE_JAR" "$BASE_URL/api/v1/analytics/benchmarks"
```

GET /api/v1/experiments returns summaries ordered by descending creation time
then UUID. Filter by problem_id or kind. limit defaults to 25 and accepts
1–100. offset starts at zero. New inserts can shift offset pages.

| kind | experiment_id | Detail from GET /api/v1/experiments/{id} |
| --- | --- | --- |
| decision | decision_id | Saved recommendation, estimates and options |
| job | job_id | State, attempts, reason, linked decision and execution when available |
| benchmark | execution_id | Offline measurement, feature vector, batch and execution |
| execution | execution_id | Standalone execution without a job or benchmark |

A recommendation and its jobs are distinct entries. A job's execution is
embedded once. Job failures before a result was recorded have no execution.
No raw exceptions, session tokens or idempotency keys are returned. Job detail
uses the same lazy timeout check as the jobs API. History follows the source
records' lifetimes, including cascading removal with a deleted confirmation.

## Analytics

- Routing groups decisions by strategy, rules version, model version and
  selected solver. A null solver represents no recommendation. Each decision
  counts once, even if several jobs use it. linked_jobs includes alternatives,
  selected_jobs counts matches by ID. Status totals cover linked jobs in their
  persisted states. Pending jobs may not yet have a terminal state.
- runtime_mae_seconds averages absolute differences between predicted and
  measured execution seconds. runtime_pairs counts completed jobs with a
  numeric forecast and matching selected solver ID, solver version and
  backend ID. Queue time is excluded. With no eligible pairs the mean is
  null. Rule-based decisions do not acquire synthetic predictions.
- Benchmarks group offline observations by solver ID, solver version and
  backend ID. Counts cover all observations, verified candidates, ERROR and
  TIMEOUT. Mean seconds include failed measurements. No estimates are
  presented as invoices or measured cloud spending. Empty histories return
  empty arrays.

## Explicit learning grants

Default training reads only the signed-in account's benchmarks. The optional
offline workflow requires a grant from the contributing account to one named
account in another tenant. It covers that source account's existing and future
benchmark observations while active. Each command authenticates the acting
account using a password prompt. Verify both account UUIDs before granting.
These commands are examples and do not run as part of deployment.

```sh
uv run qx-router --tenant "$SOURCE_TENANT" --username "$SOURCE_NAME" \
  --grant-learning "$RECIPIENT_TENANT" "$RECIPIENT_USER_ID"

uv run qx-router --tenant "$RECIPIENT_TENANT" --username "$RECIPIENT_NAME" \
  --retrain-with "$SOURCE_TENANT" "$SOURCE_USER_ID"

uv run qx-router --tenant "$SOURCE_TENANT" --username "$SOURCE_NAME" \
  --revoke-learning "$RECIPIENT_TENANT" "$RECIPIENT_USER_ID"
```

The separate shared command combines up to 2,000 recent benchmark records
from each account and applies the [same pairing and holdout gates](routing.md).
Only benchmark records enter training. The recipient's model is bound to the
grant UUID. No other account's history, raw assignments or model trees are
exposed through analytics. Learned outputs can still reflect source data.
Pinned deployments disallow granting and starting shared training.

Revocation waits for any active training transaction using that grant.
Subsequent model lookups reject the shared snapshot and use fixed rules
unless another eligible model is trained. A fresh grant does not reactivate
an old snapshot. Revocation does not erase historical decisions, stored
artifacts or previously returned results.

Downgrade removes decision history, job links, grants and shared models
because the preceding release cannot enforce consent. Back up the database
and drain workers before rollback. Local models and original executions remain.
