# Phase 6 classical placement

The authenticated API queues a [job](jobs.md) for a proposed assignment.
It never contacts cloud providers or changes infrastructure. From backend,
run `uv sync --locked` and `uv run alembic upgrade head` with the application
database configured. Migration 0007_executions stores each result under
the tenant, account and execution UUID. A composite foreign key ties the
record to that account's confirmation and exact problem digest. Downgrade
drops execution history. Deleting a confirmation cascades to its executions.

## Supported placement model

Use [QX-IR 1.1.0](qx-ir.md) with an optimization objective and placement.
Review the array order before confirming. For every workload index i and
resource index j, declare exactly one binary variable x_i_j with bounds
0 and 1. Indices start at zero. A value of 1 assigns workload i to host j.
Include every pair even for incompatible regions. Supply a positive integer
cost per pair in objective.coefficients and direction minimize. All costs
must describe the same planning horizon and unit. Document the unit in
metadata when using scaled prices. No external price lookups or implicit
zero prices are supported.

Each workload is assigned exactly once to a resource in an allowed region.
CPU millicores and memory MiB are independently bounded per resource.
Affinity requires the same host and anti-affinity requires distinct hosts.
Additional linear constraints on the binary variables use <=, >= or ==.
For example x_0_0 == 1 pins the first workload to the first resource.

Inputs are limited to 4096 pairs, 1024 explicit rows, 50000 explicit row
terms and 20000 affinity rule/host combinations. All objective coefficients,
row coefficients and right-hand sides must be integers of absolute value
at most 1000000000. External data references are unsupported. A generic
linear cloud example without the above mapping cannot be solved directly.

## Request flow

[Sign in](auth.md). POST [the feasible synthetic document](../backend/examples/classical-feasible.json)
to /api/v1/problems. Display the saved document and obtain explicit review
through [POST /api/v1/compiler/confirm](compiler.md). Only that account can
execute its confirmed snapshot. Pass the saved UUID and the selected solver:

```sh
curl -b "$COOKIE_JAR" -H "X-QX-CSRF: $CSRF" -H 'Content-Type: application/json' \
  -d "{\"problem_id\":\"$PROBLEM_ID\",\"solver_id\":\"ortools-cp-sat\"}" \
  "$BASE_URL/api/v1/compute/classical"
# Set JOB_ID from the HTTP 202 response. Poll until terminal.
curl -b "$COOKIE_JAR" "$BASE_URL/api/v1/jobs/$JOB_ID"
# Set EXECUTION_ID from the job when available.
curl -b "$COOKIE_JAR" "$BASE_URL/api/v1/executions/$EXECUTION_ID"
```

Use the same Idempotency-Key header on retries to prevent duplicate jobs. The API does not accept budget, placement or policy
overrides. The default ortools-cp-sat runs OR-Tools CP-SAT on a single
local CPU worker. exact-enumeration searches at most 100000 combinations
(resource count raised to workload count). Select it explicitly for small
cases. Both minimize the same total assignment cost. Each worker processes one job at a time. Local adapters have no paid
API calls. Compute budget is separate from the assignment objective and
does not cap placement cost. For that, add a linear cost constraint.

The search deadline is the smaller of the confirmed time limit and 60 seconds.
CP-SAT receives remaining time after model construction. Enumeration checks
the clock per candidate. These are cooperative solver limits. Validation,
database work and verification can add request latency. Both methods seek
exact solutions even when the policy permits a nonzero gap.

## Results

HTTP 200 includes execution_id, problem_id, problem_digest, solver_id,
solver_version, backend_id, UTC started_at, measured elapsed_seconds for
solving and verification, effective time_limit_seconds, compute_budget,
currency, verified and result. The retrieval endpoint returns the stored
record only to its originating tenant and user.

- OPTIMAL indicates a solver proof or completed exhaustive search.
- FEASIBLE returns a checked incumbent without an optimality guarantee.
- INFEASIBLE indicates a solver conclusion that no placement exists.
- TIMEOUT indicates the deadline was reached with no candidate.
- UNKNOWN means no conclusive result.
- ERROR covers solver failures and rejected candidates.

Only OPTIMAL and FEASIBLE include a non-null assignment and objective.
The verifier recomputes the cost, membership, capacities, region compatibility,
affinities and all linear rows from the original document. verified only
indicates successful independent candidate checks. It does not certify a
proof of optimality or infeasibility. A failed check suppresses the candidate.

Missing login returns 401. Invalid CSRF returns 403 or 422 for a missing
header. Unknown or inaccessible records return 404. Missing confirmation
returns 409. Invalid or unsupported models return 422. Unavailable dependencies return 503. Worker failures appear on the job.

The feasible fixture has minimum cost 4 (api and cache on host-east, db on
host-west). The [infeasible fixture](../backend/examples/classical-infeasible.json)
reduces aggregate CPU below the three workloads' demand. All inputs are
synthetic. Neither fixture represents pricing or benchmark data.
