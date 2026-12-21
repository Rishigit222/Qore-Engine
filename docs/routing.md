# Phase 8 · Adaptive Computational Router

From the backend directory, run `uv sync --locked` and `uv run alembic upgrade head`.
Revision 0008_routing adds qx_benchmarks and qx_router_models. Both use tenant
and account keys. Benchmark observations reference their execution. Model
snapshots are separate from executions and contain trained trees, versions,
feature bounds, ordered batch IDs and evaluation metrics. Downgrading removes
both new tables and their data. Linux LightGBM installations need libgomp.

## Request a recommendation

[Sign in](auth.md), store a [placement](classical.md) or [Max-Cut graph](quantum.md)
and [confirm the reviewed document](compiler.md). Send the session cookie and
X-QX-CSRF header with POST /api/v1/router/decide. Substitute the actual ID.

```json
{
  "problem_id": "00000000-0000-4000-8000-000000000001",
  "quantum_options": {"shots": 256, "allow_paid": false}
}
```

Only problem_id is required. The reviewed policy controls budgets, time and
permissions. Optional quantum_options use the Phase 7 schema. A recommendation
does not start a solver, contact AWS, reserve a device or grant execution rights.
Compute endpoints recheck permissions independently.

Save decision_id to link a later job to this recommendation.
Read selected, ordered alternatives, excluded reasons, explanation and
quantum_suitable. A null selection with HTTP 200 means no solver qualifies.
Unauthorized sessions return 401, invalid CSRF 403, unknown or other-tenant
problems 404, missing confirmation 409 and invalid requests 422.
The response includes the reviewed digest and rule and model versions.

### Stage A · Eligibility and fallback

Each registered solver assesses its own supported input profile. Disabled
backends and mocks are excluded. Placement enumeration stops qualifying
above 100,000 combinations. Quantum suitability means at least one eligible
quantum adapter, with no claim of speedup. Hardware requires all Phase 7
opt-ins and an explicit USD cap within deployment and problem limits.
Cost is estimated provider fees in USD. Local fees are zero and exclude
infrastructure costs. Time limits are upper bounds for solver work.

Fixed rules sort by fee, prefer CP-SAT on ties and then use solver ID.
For the small placement example this selects CP-SAT and lists enumeration
second. With strategy rule_based, model_version, score and all performance
predictions are null. The endpoint never invents runtime or confidence.

### Collect evidence explicitly

Use the backend database environment and an account that confirmed the input.
The CLI prompts for the account password. Never put it in a command argument.

```sh
uv run qx-router --tenant "$TENANT_ID" --username "$USER_NAME" --benchmark "$PROBLEM_ID"
uv run qx-router --tenant "$TENANT_ID" --username "$USER_NAME" --retrain
```

Benchmarking runs each compatible local placement solver once or one local
PennyLane simulation with default options. It skips paid and mock adapters.
Each run uses its own confirmed time allowance capped at 60 seconds. Two
placement runs can therefore consume up to two solver allowances. Execution
history preserves provenance, verification and failures. The benchmark table
adds batch and formulation keys, measured seconds, outcome, objective, solver
version and a deterministic numeric projection of Phase 4 features and policy.
A partial batch cannot train the paired model.

### Stages B–D · Prediction, ranking and retraining

Training is explicit and scoped to one account. It considers the latest
2,000 observations, retaining the newest complete CP-SAT and enumeration
pair per formulation for current solver versions. The digest excludes ID,
metadata and policy. Distinct JSON list orders can still form different groups.
The minimum is 50 paired formulations (100 observations). Sorted formulation
hashes place every fifth group in the holdout, starting with the first.
These thresholds are engineering defaults, not statistical guarantees.

LightGBM fits three single-threaded regressors per solver with 24 rounds
each and a cooperative 30-second training deadline. Features cover size,
density, capacity utilization, region and affinity structure, time and gap.
Quality estimates the probability of a verified OPTIMAL outcome. Reliability
estimates a verified result or an INFEASIBLE solver outcome. Neither value
is a proof. Runtime is in seconds. The ranking utility is

```text
0.40 * quality + 0.30 * reliability
+ 0.20 * max(0, 1 - runtime_seconds / time_limit_seconds)
+ 0.10 / (1 + cost_usd)
```

Uncertainty is each solver's mean absolute utility error on the holdout.
It is an aggregate error, not a per-request confidence interval. Retraining
writes a new UUID snapshot. The latest snapshot qualifies only if its mean
held-out utility strictly exceeds the fixed CP-SAT baseline, versions and
candidate signatures match, and input features lie within training ranges.
Outside those ranges the holdout comparison also uses fixed rules.
A tie, insufficient evidence or an incompatible snapshot keeps rule_based.
Only paired placement uses learned rankings. Quantum routing remains rule-based.

Tests use disposable data. No deployment-specific performance gain follows
from the test runs. Validate against representative workloads before relying
on a model. Ordinary retraining is account-local. See [explicit learning grants](experiments.md) for the separate opt-in path.
