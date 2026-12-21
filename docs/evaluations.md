# Phase 10 · Candidate evaluator

POST /api/v1/evaluations checks a batch against one confirmed problem.
It reads the original QX-IR and optional stored executions. It does not
start a job, submit a provider task or modify the execution history.
The response is computed on demand. Evaluation itself needs no new migration.

## Request

[Sign in](auth.md), save the [placement example](../backend/examples/classical-feasible.json)
and [confirm](compiler.md) that exact input. Use the session cookie and
X-QX-CSRF header. Replace the example problem_id with the server-issued UUID.

```json
{
  "problem_id": "00000000-0000-4000-8000-000000000001",
  "candidates": [
    {"assignment": {"api":"host-east","cache":"host-east","db":"host-west"}},
    {"assignment": {"api":"host-east","cache":"host-east","db":"host-west"},
     "objective": 0, "status": "OPTIMAL"}
  ]
}
```

Each candidate is either an inline assignment or a single execution reference
such as `{"execution_id":"00000000-0000-4000-8000-000000000002"}`. Use the
execution_id from a [job](jobs.md). The two forms can be mixed in one batch.
The caller must own each referenced execution and confirm the same problem
ID and digest. The evaluator checks the stored assignment again even when
the original record says verified.

The batch accepts 1–32 items. An inline assignment maps up to 1,000 names
to strings. Optional claims include a signed 64-bit integer objective and
FEASIBLE or OPTIMAL status. Extra fields, fractional claims, booleans and
numeric bit values are rejected.

## Worked response

For the example above, both assignments cost 4. The second item violates
the objective check and cannot win the comparison.

```json
{
  "schema_version": "1.0.0",
  "problem_id": "00000000-0000-4000-8000-000000000001",
  "problem_digest": "0c7154a636e97348a3125f03f9212df7a8465324e7a0a78397dbf592e4ee815a",
  "direction": "minimize",
  "objective_bound": 4,
  "bound_method": "independent_assignment_minima",
  "best_objective": 4,
  "candidates": [
    {
      "index": 0,
      "execution_id": null,
      "claimed_status": null,
      "claimed_objective": null,
      "recomputed_objective": 4,
      "violations": [],
      "feasible": true,
      "accepted": true,
      "best_found": true,
      "proven_optimal": true
    },
    {
      "index": 1,
      "execution_id": null,
      "claimed_status": "OPTIMAL",
      "claimed_objective": 0,
      "recomputed_objective": 4,
      "violations": [
        "objective_mismatch"
      ],
      "feasible": true,
      "accepted": false,
      "best_found": false,
      "proven_optimal": false
    }
  ]
}
```

## Interpretation

- feasible means the assignment passes every structural and hard constraint.
  A complete assignment can still have a false objective claim.
- accepted requires feasibility and a matching objective when supplied.
  Missing assignments and invalid keys have no recomputed score. A stored
  execution with no candidate yields no_assignment.
- best_found includes every accepted tie for the best recomputed objective
  in this request. With no accepted candidate, best_objective is null.
  There is no inference of problem infeasibility.
- proven_optimal requires acceptance and equality with an independently
  calculated global bound. A solver or caller's claimed_status is reported
  for comparison only. A false proof flag means no proof was established.
  A loose bound can leave even a truly optimal candidate unproven.

For [placement](classical.md), keys must match the workload set exactly.
The evaluator reconstructs the selected matrix entries, sums assignment costs
and checks hosts, regions, CPU, memory, affinity, anti-affinity and linear rows.
The lower bound sums the cheapest host price per workload while relaxing
the other constraints. Every feasible placement must cost at least that much.

For [Max-Cut](quantum.md), assign each node exactly one string value, "0" or
"1". The objective sums original weights across the partition. The upper
bound starts at total edge weight. Every triangle has an uncut edge, so
subtract the lightest weight for each edge-disjoint triangle found in sorted
node order. Removing the triangle edges before considering another prevents
double counting. Neither the QUBO energy nor a stored baseline establishes proof.

## Errors and limits

A well-formed comparison returns HTTP 200 with per-item violations in input
order. Missing login returns 401. Invalid CSRF returns 403. Missing CSRF or an
invalid schema returns 422. Unknown or inaccessible records return 404.
Missing confirmation and snapshot mismatches return 409. Unsupported profiles
return 422. Evaluation checks a cooperative deadline of the smaller of three
seconds and the confirmed time limit after loading the reviewed document.
Deadline expiry returns 503 without a partial ranking.
