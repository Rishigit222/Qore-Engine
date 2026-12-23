# Project QX v0.17.0 — Production infrastructure and security

See the [production runbook](production.md) for infrastructure, audit and metering.
See the [specification](QX_SPEC.md), [QX-IR and migration guide](qx-ir.md),
[compiler](compiler.md) and [feature extraction](features.md).
Authenticated GET /api/v1/solvers exposes the [solver registry](solvers.md).
See [classical execution](classical.md) for CP-SAT and exact enumeration.
See [quantum execution](quantum.md) for Max-Cut, device discovery and paid-run controls.
See [routing](routing.md) for solver recommendations and offline benchmarks.
Compute requests now return HTTP 202. See [jobs and workers](jobs.md) for polling and retries.
Use [candidate evaluation](evaluations.md) to check objectives and compare assignments.
See [experiment memory](experiments.md) for linked predictions, observations and consent.
Apply 0012_security and follow the [authentication guide](auth.md) to provision
accounts. Problem, compiler and solver routes require authenticated sessions.
Explicit confirmation is required before each distinct problem can be solved.

The following Phase 1 notes describe the previous release and setup.

# Backend Foundation API — v1

The application factory is `backend/app/main.py:create_app`. The current
distribution version is 0.3.0. API contract version remains v1.

## Endpoint contracts

| Method | Path | Response |
| --- | --- | --- |
| GET | /health | 200: process alive |
| GET | /ready | 200: ready with database connected; 503: process or database unavailable |
| GET | /api/v1/system/info | 200: public non-sensitive service metadata |

```json
{"status":"alive","service":"qx-backend","version":"0.3.0"}
```

```json
{"status":"ready","service":"qx-backend","version":"0.3.0","database":"connected"}
```

```json
{"service":"qx-backend","version":"0.3.0","api_version":"v1","environment":"local"}
```

The readiness service checks app lifespan state and asks the injected
PostgresHealthRepository to acquire a real connection and execute `SELECT 1`
on every probe. A database error returns 503 even if process health remains 200.
No cached positive status or synthetic readiness is used in the canonical
backend. Connections are pooled with pre-ping, configured pool wait, driver
connection timeout, statement timeout and lock timeout. These limits are not
a guaranteed end-to-end deadline across all possible network/DNS failure modes.
Readiness tests connectivity, not schema revision compatibility or any future
solver, AI, queue or cloud resource.

Earlier `/api/v1/health/live` and `/api/v1/health/ready` remain aliases with their
earlier successful response shapes; both use the current service and the
readiness alias also performs the live PostgreSQL check. Aliases are omitted
from the new OpenAPI schema. Documentation is enabled only in local/test.

## Errors and logs

The previous gateway's request context and error contracts are shared, not
reimplemented. Example of a 503 (illustrative request ID):

```json
{"error":{"code":"service_not_ready","message":"The service is not ready."},"request_id":"00000000-0000-4000-8000-000000000000"}
```

Every ASGI-dispatched HTTP response has `X-Request-ID` (server-generated UUIDv4),
`Cache-Control: no-store` and `X-Content-Type-Options: nosniff`. Error envelopes
never include submitted values, database details or original exception messages.
Validation, HTTP and unexpected errors use the original standardized contract
described in the historical [gateway contract](api-gateway.md). Protocol errors
before ASGI dispatch are outside this contract.

Structured JSON access logs use actual elapsed time, response code, matched
route, request ID and completion state; startup and shutdown have separate
JSON events. The level is configured by QX_LOG_LEVEL. Logs omit raw paths,
queries, credential headers, request bodies and exception details. Uvicorn
lifecycle messages are conventional. A 503 is not replaced with a fabricated
success when PostgreSQL is absent or rejects authentication.

## Separation of concerns

- `app.api.routes` delegates to an injected SystemService; no database access
  or business decisions reside in route functions.
- `app.services.system` owns readiness policy and system response construction.
- `app.repositories.health` performs the real SQL query behind a protocol.
- `app.database.connection` owns a lazy SQLAlchemy 2 engine and scoped sessions.
- `app.core.dependencies` resolves services and request-scoped sessions.
- `app.models.base` defines declarative metadata; migrations are explicit.

## Administration

Login and session identity include role. GET /api/v1/admin/usage returns
the current tenant UTC day, requests, jobs, execution count and elapsed
seconds, reserved_microusd and daily_cap_microusd. GET /api/v1/admin/audit
accepts limit (1–100, default 25) and returns the latest events first.
Both require an admin session. Protected requests can return 403 for role
denials and 429 for throttling or exhausted reservations. See the development
OpenAPI document for response types.
