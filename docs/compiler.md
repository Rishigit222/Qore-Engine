# Phase 3 compiler

[Sign in](auth.md) and send X-QX-CSRF on all compiler requests.

Parsing and validation neither save nor execute problems. POST JSON to
`/api/v1/compiler/parse` with explicit bounds and a compute policy.

```json
{"text":"Minimize 4 workers; workers is an integer from 0 to 10; workers must be at least 3","policy":{"time_limit_seconds":30,"budget":1.5,"currency":"USD"}}
```

A compiled response includes provider, plan, an empty questions list and a
QX-IR 1.0.0 problem. POST just that problem to `/api/v1/compiler/validate`
for schema validation (200 with normalized data or 422). This checks structure
and references without proving feasibility. All six Phase 2 kinds are accepted.

Missing information returns needs_clarification with questions and a null
problem. POST the original text with additional clauses and policy to
`/api/v1/compiler/clarify`. To replace a mistaken clause, resubmit corrected
text to parse instead.

```json
{"text":"Minimize 4 workers","answers":["workers is an integer from 0 to 10","workers must be at least 3"],"policy":{"time_limit_seconds":30,"budget":1.5,"currency":"USD"}}
```

Use up to 32 clauses and 1024 combined characters. Separate clauses with
semicolons, newlines or sentence periods. Generation supports explicit linear
minimize/maximize goals or "Find a feasible solution", sums such as 2*x + y,
integer, binary or continuous variables with both bounds, and <=, >= or ==
constraints. Names are case sensitive. Other intents require clarification or
structured input. The model labels exact source clauses. The compiler extracts
coefficients and bounds from the source and validates against the selected IR version.
It retries malformed plans once, then returns 502. Provider failures return 503.

QX_AI_PROVIDER defaults to mock, a local rule-based adapter. For paid AWS
calls set QX_AI_PROVIDER=bedrock, QX_BEDROCK_REGION and QX_BEDROCK_MODEL_ID.
Use an AWS role with model invocation access and a Converse model supporting
forced tool use. Request text and answers leave the service in this mode.
Keep private until production rate limits are deployed. Each request
allows at most two model calls, each with 2048 output tokens, 3 s connection
and 15 s read timeouts. The QX-IR budget applies to future solving, not AWS
inference. Local SDK stub tests do not establish live model compatibility.

## Clarification and cloud inventory

Both parse and clarify return parallel arrays. Each missing_fields entry names
the missing or invalid input for the question at the same index. Paths use
zero-based indices, for example placement.workloads.0.memory_mib. A clauses.2
path asks for the third source clause to be restated. A problem path indicates
a whole-document consistency error. Missing required inputs produce HTTP 200
with status needs_clarification and problem null. Malformed data such as a
negative resource capacity produces 422. No partial problem is saved.

Send the full text, current policy and current placement again on clarify.
The answers array is optional for structured corrections. For QX-IR 1.1.0,
supply placement directly as in [the example](../backend/examples/placement.json):

```json
{
  "text": "Minimize workers; workers integer from 1 to 4",
  "policy": {"budget": 0, "time_limit_seconds": 20, "currency": "USD"},
  "placement": {
    "workloads": [{"name": "api", "cpu_millicores": 500, "memory_mib": 256, "allowed_regions": ["east"]}],
    "resources": [{"name": "host", "cpu_millicores": 2000, "memory_mib": 4096, "region": "east"}],
    "affinities": []
  }
}
```

The compiler requests inventory for explicit placement or the words cloud,
workload, workloads or placement. Omitted affinities need clarification.
An explicit empty array means none. Only the text clauses go to the model.
Inventory does not generate assignment variables, prices or extra constraints.
Supply all linear relationships explicitly. Unsupported prose requires
restatement. Decimal literals that would change on conversion are rejected.

A successful draft lists applied QX-IR policy defaults in assumptions. Review
them with the full normalized problem, especially permissions and budget.
The compiler never supplies a missing time limit, budget or currency.
confirmation_required is always true on draft responses.

## Explicit review

Apply `uv run alembic upgrade head` from backend. Revision 0006_confirmations
adds qx_confirmations. Existing problems start unconfirmed. Downgrading to
0005_auth removes receipts and preserves problems, users and sessions.

1. POST the compiled problem to /api/v1/problems and keep the returned problem_id.
2. Display the saved normalized document and assumptions. Only after a user
   explicitly accepts them, POST /api/v1/compiler/confirm with the fields below.
   reviewed_problem is the reviewed QX-IR without its server-generated ID.

```js
// In the explicit confirmation click handler, using the displayed snapshot
const {problem_id, ...reviewed_problem} = displayedProblem
const response = await fetch("/api/v1/compiler/confirm", {
  method: "POST", credentials: "same-origin",
  headers: {"Content-Type": "application/json", "X-QX-CSRF": csrfToken},
  body: JSON.stringify({problem_id, reviewed_problem, confirmed: true})
})
```

HTTP 200 returns problem_id, user_id, digest and confirmed_at. The digest is
SHA-256 of normalized QX-IR JSON with sorted keys and compact separators.
Array order matters. A repeat returns the same receipt. Validation alone
does not confirm anything. Missing or nonliteral approval returns 422, a
different reviewed document returns 409, and unknown or out-of-tenant IDs
return 404. The session determines tenant and account. Every POST requires CSRF.

[Classical execution](classical.md) uses the document returned by
`app.compiler.confirmation.require_confirmed` for the authenticated account.
The guard rejects a missing or mismatched receipt. Approval never transfers
between users or covers a different policy or inventory. A separate feature
snapshot cannot override the approved document. Confirmation alone starts no solver or job.
