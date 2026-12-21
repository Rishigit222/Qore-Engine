# Phase 3 compiler

[Sign in](auth.md) and send X-QX-CSRF on all compiler requests.

The stateless compiler neither saves nor executes problems. POST JSON to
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
coefficients and bounds from the source and validates against ProblemCreate.
It retries malformed plans once, then returns 502. Provider failures return 503.

QX_AI_PROVIDER defaults to mock, a local rule-based adapter. For paid AWS
calls set QX_AI_PROVIDER=bedrock, QX_BEDROCK_REGION and QX_BEDROCK_MODEL_ID.
Use an AWS role with model invocation access and a Converse model supporting
forced tool use. Request text and answers leave the service in this mode.
Keep private until production rate limits are deployed. Each request
allows at most two model calls, each with 2048 output tokens, 3 s connection
and 15 s read timeouts. The QX-IR budget applies to future solving, not AWS
inference. Local SDK stub tests do not establish live model compatibility.
