# Project QX — Backend

**Phase 1: API Gateway (v0.2.0).** QX is a planned backend-agnostic computational
intelligence platform. The first product, QX Cloud, will address cloud infrastructure
optimization and MSP operations.

The repository provides a typed foundation and a working FastAPI HTTP gateway.
It does **not** yet understand problems, execute optimization, connect to a database
or contact AWS. Health reports reflect this process only.

## Requirements

- Python 3.12+ (locally verified on 3.12; CI is configured for 3.12, 3.13 and 3.14).
- [uv](https://docs.astral.sh/uv/) 0.13.15 (used for the dependency lock).
- Git; Docker is optional.

## Quick start

From the extracted project directory, on PowerShell, macOS or Linux:

```sh
uv sync --locked
uv run --locked qx-config
uv run --locked qx-serve
```

The last command starts Uvicorn on loopback, port 8000. In a second terminal:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/v1/health/live
Invoke-RestMethod http://127.0.0.1:8000/api/v1/health/ready
```

On Linux/macOS, use `curl -i http://127.0.0.1:8000/api/v1/health/ready`.

| Endpoint | Description |
| --- | --- |
| `GET /api/v1/health/live` | HTTP process is alive (200) |
| `GET /api/v1/health/ready` | Gateway lifespan started (200); otherwise 503 |
| `GET /docs` | Swagger UI (local/test only) |
| `GET /redoc` | ReDoc (local/test only) |
| `GET /openapi.json` | OpenAPI contract (local/test only) |

Read the complete [API Gateway contract](docs/api-gateway.md) for response formats,
error codes, request IDs, readiness semantics and limitations. Swagger UI/ReDoc
can depend on externally hosted assets; the JSON contract is available locally.

## Configuration

The original `qx-config` and `python -m qx` diagnostics are preserved. They validate
configuration, print a non-secret JSON allowlist and exit; they do not start
a server or probe external services. Invalid settings cause exit status 2.

For an explicit local dotenv file, copy the example:

```powershell
Copy-Item .env.example .env
uv run --locked qx-config --env-file .env
uv run --locked qx-serve --env-file .env
```

On macOS/Linux use `cp .env.example .env` instead. Without an explicit dotenv path,
only the process environment and defaults are read. Process environment overrides
a supplied dotenv file. The dotenv file is for QX settings only; unknown entries
fail validation. Unrelated process environment variables are ignored.

| Setting | Default | Allowed values |
| --- | --- | --- |
| `QX_ENVIRONMENT` | `local` | `local`, `test`, `staging`, `production` |
| `QX_LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL` |

Values are case-sensitive; setting names are case-insensitive. Missing settings
use defaults; empty or invalid values fail. The log level controls gateway access
logs and Uvicorn's lifecycle logger. Local/test environments enable API docs; staging
and production disable those docs. This setting alone does not harden a deployment.

`qx-serve --help` describes the bind options; the default is `127.0.0.1:8000`.
Do not expose the gateway publicly yet. It contains only non-sensitive health
probes, not protected operations, and has no authentication, rate limiting or TLS.
Use explicit network bindings only in controlled environments.

Do not commit credentials to source code, dotenv examples or container layers.
Future service credentials will use environment variables or AWS Secrets Manager/
role-based AWS credential resolution. No credentials are required in Phases 0–1.

## Quality checks

```sh
uv run --locked ruff format --check .
uv run --locked ruff check .
uv run --locked mypy
uv run --locked pytest --cov=qx --cov-report=term-missing
uv build
```

Ruff is the formatter/linter, mypy is strict, and pytest covers settings,
HTTP contracts, middleware, lifespan and a real localhost Uvicorn process.
The existing branch-aware coverage gate remains 90%. On systems with Make,
`make check` combines the four checks and `make serve` starts the gateway.

Commit the updated `uv.lock` whenever dependencies change. Use `uv lock` to
resolve changes and repeat the quality checks; use `uv sync --locked` otherwise.

## Docker

```sh
docker build -t qx-gateway:0.2.0 .
docker run --rm -p 127.0.0.1:8000:8000 qx-gateway:0.2.0
```

The image definition runs the gateway as a non-root user, using runtime-only
dependencies and a readiness-based container health check. The original diagnostic
is still accessible with `docker run --rm qx-gateway:0.2.0 qx-config`.

Docker and GitHub Actions could not execute in the local verification environment;
see [Phase 1 verification](docs/phase-1.md). Database/queue services and Compose
configuration will be introduced when actual modules require them.

## Project structure

```text
src/qx/                     Installable, typed Python package
  config.py                 Validated immutable settings
  cli.py                    Configuration diagnostic
  __main__.py               python -m qx entry point
  api/
    app.py                  Composition root and application factory
    health.py               Liveness, readiness and per-app state
    schemas.py              Strict HTTP response contracts
    errors.py               Safe error envelopes and exception handlers
    middleware.py           Request correlation and failure boundary
    access_log.py           JSON access records
    server.py               Uvicorn runner
tests/unit/                 Configuration, contracts and runner tests
tests/integration/          ASGI and real subprocess HTTP tests
docs/                       Architecture, API contract and phase reports
.github/workflows/          Automated quality and container smoke tests
```

See [architecture](docs/architecture.md), [engineering protocol](AGENTS.md),
[Phase 0 verification](docs/phase-0.md), and [Phase 1 verification](docs/phase-1.md).

## Development phases

Phases 0 and 1 are implemented. Phase 2 (QX-IR) requires explicit owner approval.
No module is represented as implemented until its actual behavior and tests exist.
