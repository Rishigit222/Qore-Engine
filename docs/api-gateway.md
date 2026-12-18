# QX API Gateway contract — v1

Package version 0.2.0, Phase 1. The API contract version (`/api/v1`) is distinct
from the Python distribution version. The gateway is an HTTP transport boundary,
not the QX intermediate representation or an optimization service.

## Routes

| Method and path | Success | Failure |
| --- | --- | --- |
| `GET /api/v1/health/live` | 200, `status: alive` | 500 for internal failure |
| `GET /api/v1/health/ready` | 200, `status: ready` | 503 before lifespan startup or after shutdown; 500 for internal failure |

Successful readiness response (actual contract):

```json
{"status":"ready","service":"qx-backend","version":"0.2.0"}
```

Liveness confirms only that this HTTP process can answer. Readiness is a real
per-application lifecycle state: false by default, true during ASGI lifespan
after startup, false on shutdown. Startup never runs external service probes
because no external service is configured. This cannot imply ready databases,
queues, schedulers, AI models, solvers or quantum backends. Future required
dependencies must add explicit bounded readiness checks in their own phases.

Routes are case-sensitive, and a trailing slash is not silently redirected.
The versioned router uses the complete `/api/v1/health` prefix.

## Error envelope

Example of a 404 body (illustrative request ID):

```json
{
  "error": {
    "code": "not_found",
    "message": "The requested resource was not found."
  },
  "request_id": "00000000-0000-4000-8000-000000000000"
}
```

The error code is stable, the message is safe and human-readable, and
`request_id` matches the response header. Client code must use the HTTP status
and code, not parse the message.

| HTTP status | Code |
| --- | --- |
| 400 | `bad_request` |
| 401 | `unauthorized` |
| 403 | `forbidden` |
| 404 | `not_found` |
| 405 | `method_not_allowed` |
| 409 | `conflict` |
| 413 | `payload_too_large` |
| 415 | `unsupported_media_type` |
| 422 | `invalid_request` |
| 429 | `too_many_requests` |
| 500 | `internal_server_error` |
| 503 | `service_not_ready` |
| Other application HTTP errors | `http_error` |

This mapping is a general error contract, not an assertion that authorization,
rate limiting or body-size enforcement has been implemented. Generic handlers
sanitize application HTTP errors, request validation errors and unexpected
failures before response-start, using the same shape. `Allow`,
`WWW-Authenticate` and `Retry-After` are preserved when emitted by application
HTTP exceptions; no raw exception detail or submitted validation value is echoed.

If a future streaming response has started, a subsequent failure cannot change
its HTTP status. Middleware logs the actual status and incomplete/error state and
propagates a sanitized interruption; it does not attempt a second response.
Protocol-layer errors generated before ASGI dispatch (e.g. malformed HTTP) are
outside this envelope.

## Request correlation and headers

Each HTTP request receives a fresh server-generated UUIDv4 in `X-Request-ID`.
Caller-supplied IDs are deliberately not trusted or echoed. Failures include
the same ID in the JSON envelope. This is per-request correlation, not
distributed tracing. Responses also carry `Cache-Control: no-store` and
`X-Content-Type-Options: nosniff` as gateway defaults.

## Structured access logs

One gateway-owned JSON access record is written to stderr after processing a
request, subject to `QX_LOG_LEVEL`. Fields:

- `event` = `http_request`; `level` is INFO (success), WARNING (4xx/incomplete),
  or ERROR (5xx/unhandled exception).
- `request_id`, method, matched route template (or null), and actual HTTP status
  if a response started (or null).
- `duration_ms`: elapsed wall time measured with a monotonic performance clock;
  this is gateway processing time, not an optimization/solver benchmark.
- `completed`: whether the final response body was sent successfully to ASGI.
- `unhandled_error`: whether the middleware intercepted an unexpected exception.

Raw URL/path values, path parameters, query strings, authorization headers,
request/response bodies and original exception details are intentionally absent.
Unrecognized HTTP methods are logged as OTHER. The runner disables Uvicorn's
raw access logger, server-identification header, forwarded-header trust and
WebSocket support. Uvicorn startup/shutdown logs remain conventional, not JSON.
If invoking Uvicorn directly instead of `qx-serve`, configure equivalent
transport/logging options yourself.

## Application composition

`qx.api.app.create_app(settings: Settings | None = None) -> FastAPI` creates a
new isolated application; when no settings object is passed, the foundation
loader validates process environment. The factory does not make external
connections or change global root logging. The ASGI lifespan owns runtime state.
The launcher accepts an explicit dotenv path; the default host is loopback.

The OpenAPI document contains only implemented health routes. The docs are
available at `/docs`, `/redoc` and `/openapi.json` when the environment is local
or test. In staging or production, all three return 404. Documentation response
HTML is tested; fetching frontend CDN assets is not part of offline verification.

## Security and scope boundaries

Phase 1 exposes only process health and local/test documentation. No business
data, user identity, problem submission or cloud operation is accessible.
Authentication, authorization, TLS, rate limiting, deployment perimeter rules,
request body quotas for future business endpoints and distributed tracing are
not implemented. Add appropriate authentication and budgets **before** exposing
protected/computational operations. Do not treat this gateway as safe for public
production deployment. No service credentials or external-service mocks are needed.

Test-only routes used to exercise validation, application errors, parameter
redaction and streaming failure are defined inside tests; they are not registered
in the shipped application.
