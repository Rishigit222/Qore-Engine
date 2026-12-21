# Phase 7 · Quantum Max-Cut

## Local run

Sync the locked backend environment and apply migrations through
0011_memory. Start a [worker](jobs.md) alongside the API.

1. [Sign in](auth.md). GET /api/v1/quantum/devices reports locally configured
   availability and backend mode. It never polls AWS or promises live capacity.
2. POST [the weighted triangle](../backend/examples/max-cut.json) to
   /api/v1/problems. Review and confirm that exact document with
   /api/v1/compiler/confirm as described in [the compiler guide](compiler.md).
3. POST /api/v1/compute/quantum with the session, CSRF header and returned
   problem ID. Replace the example UUID below.

```json
{
  "problem_id": "00000000-0000-4000-8000-000000000001",
  "solver_id": "pennylane-qaoa",
  "options": {
    "qubits": 3, "depth": 2, "optimizer": "coordinate_search",
    "evaluations": 12, "shots": 256, "seed": 42
  }
}
```

4. Poll the HTTP 202 Location URL for job status and execution_id. Paid jobs
   require an Idempotency-Key header on submission. Read the saved result with GET /api/v1/executions/{id} using execution_id.
   Check result.status and verified before using an assignment. The quantum
   field records the mode, QUBO, settings, baseline, sampled gap, angles and
   provider metadata when available. Elapsed time includes the baseline and
   local training. There is no claim of quantum advantage.

## Supported profile and checks

Use QX-IR 1.0.0 graph operation max_cut or maxcut with allow_quantum enabled.
Supply 2–10 distinct nodes and at least one undirected edge. No loops,
duplicate edges, extra objective, variables, constraints or external data.
Weights are integers from 1 through 1,000,000. Qubits match node count.
Depth ranges from 1 to 4, evaluations from 1 to 64 and shots from 1 to
4096. The request seed defaults to the document seed modulo 2^32 or zero.

For each edge (i,j,w), subtract w from both QUBO diagonals and add 2w
once to the upper triangle. Minimizing this energy maximizes the cut.
PennyLane trains QAOA angles using exact local expectations with normalized
edge weights and either coordinate_search or random_search. Only the final
circuit is sampled. The candidates come from those shots. Independent edge
scoring checks the best sample against its energy and an exact classical
enumeration with one vertex pinned. The triangle's exact optimum is 5.

A verified sample within max_relative_gap returns FEASIBLE, even on a tie
with the optimum. The default tolerance is zero. A miss returns UNKNOWN
without an assignment. Invalid results and deadline expiry return ERROR
and TIMEOUT respectively. Each worker processes one queued job at a time
with a cooperative deadline of min(policy.time_limit_seconds, 60).
A running library call may finish after the deadline. Missing confirmation
returns 409, denied permissions or spending limits 403, unsupported inputs
422 and disabled or unavailable backends 503.

## Device settings and spending

- QX_QUANTUM_ENABLED defaults to true. Set it false to disable all adapters.
- pennylane-qaoa uses seeded default.qubit. braket-mock runs the SDK's local
  simulator without AWS credentials. Its shots can vary even with fixed
  training angles. Neither mode submits a task or reports physical hardware.
- braket targets a physical QPU. QX_BRAKET_ENABLED defaults to false.
  To enable, configure QX_BRAKET_DEVICE_ARN for a compatible gate device,
  QX_BRAKET_BUCKET for results and the positive integer settings
  QX_BRAKET_TASK_MICROUSD, QX_BRAKET_SHOT_MICROUSD and QX_BRAKET_CAP_MICROUSD
  in millionths of a US dollar. Use an AWS role scoped to the configured
  device, task operations and result prefix. Never put credentials in requests.
- A confirmed policy must permit both quantum and QPU use with a USD budget.
  Each hardware request also requires options.allow_paid=true and a positive
  options.max_cost_usd. The configured task price plus shots times shot price
  must fit all three caps. Operators must verify current rates. This is a
  per-request estimate excluding storage and other charges, not a billing
  guarantee. There is no cumulative account ledger.
- The adapter checks online QPU status and submits one OpenQASM task without
  automatic retries. Device gate support and result layout must be compatible.
  Only matching task and device metadata, ordered wires and a complete binary
  measurement matrix are accepted. A task may continue and incur charges after
  a timeout or disconnect. Reconcile task status in AWS before resubmitting.
  Tests use stubbed AWS responses and do not certify live hardware.
