# Project QX v0.17.0 — Production infrastructure and security

The [frontend setup guide](frontend/README.md) covers F6 problem creation, review, job execution, independent verification, routing graphs, solver catalog, experiment history, benchmarks and browser tests.

See the [production runbook](docs/production.md) for roles, limits and AWS setup.
See the [specification](docs/QX_SPEC.md), [QX-IR and migration guide](docs/qx-ir.md),
[compiler](docs/compiler.md) and [feature extraction](docs/features.md).
Authenticated GET /api/v1/solvers exposes the [solver registry](docs/solvers.md).
See [classical execution](docs/classical.md) for CP-SAT and exact enumeration.
See [quantum execution](docs/quantum.md) for Max-Cut, device discovery and paid-run controls.
See [routing](docs/routing.md) for solver recommendations and offline benchmarks.
Compute requests now return HTTP 202. See [jobs and workers](docs/jobs.md) for polling and retries.
Use [candidate evaluation](docs/evaluations.md) to check objectives and compare assignments.
See [experiment memory](docs/experiments.md) for linked predictions, observations and consent.
Apply 0012_security and follow the [authentication guide](docs/auth.md) to provision
accounts. Problem, compiler and solver routes require authenticated sessions.
Explicit confirmation is required before each distinct problem can be solved.

The following Phase 1 notes describe the previous release and setup.

# Project QX — Backend Foundation

**Phase 1 (revised scope), v0.3.0.** This repository contains the canonical FastAPI
backend in `backend/`, including a real SQLAlchemy 2 / PostgreSQL connection
layer, Alembic migrations, health routes, strict settings, logging and tests.
No AI, quantum, optimization, cloud operations or business-domain models exist.

The previous Phase 0 foundation and Phase 1 HTTP-only gateway were preserved in
Git and moved into `backend/qx/` for compatibility and regression tests. The
current backend uses that tested HTTP middleware rather than duplicating it.

## Start the local stack

1. Install Docker with Compose v2 (or use the native Python instructions below).
2. In PowerShell, from the extracted repository:

```powershell
cd backend
Copy-Item .env.example .env
```

Open `.env` and supply your own nonempty `QX_DB_USER` and `QX_DB_PASSWORD`.
Use a strong unique password; the example contains **no credentials**. Then run:

```powershell
docker compose up --build -d
docker compose ps
```

Compose starts PostgreSQL 16, runs the explicit Alembic upgrade, and then starts
the backend. PostgreSQL and API ports are bound to loopback on the host.
`docker compose down` stops the stack while preserving the database volume.
Do not remove the volume unless you intend to delete the local database.

## Verify endpoints

In a second terminal (PowerShell):

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
Invoke-RestMethod http://127.0.0.1:8000/ready
Invoke-RestMethod http://127.0.0.1:8000/api/v1/system/info
```

| Route | Semantics |
| --- | --- |
| `GET /health` | HTTP process alive; does not require PostgreSQL |
| `GET /ready` | Lifespan started **and** a real PostgreSQL `SELECT 1` succeeded; otherwise HTTP 503 |
| `GET /api/v1/system/info` | Non-sensitive service/version/environment metadata |
| `GET /docs`, `/redoc`, `/openapi.json` | Local/test-only API documentation |

The previous `/api/v1/health/live` and `/api/v1/health/ready` paths also work;
the latter now validates PostgreSQL when served by the canonical app.

## Native Python development

Requires Python 3.12+ and uv 0.13.15. Provide a running PostgreSQL instance
with a user and database matching the environment file. If using Compose only
for PostgreSQL:

```powershell
cd backend
docker compose up -d postgres
uv sync --locked
uv run --locked --env-file .env alembic upgrade head
uv run --locked qx-serve --env-file .env
```

`qx-serve` binds to 127.0.0.1:8000 by default. It requires valid database settings
but the process can serve liveness when the database is down; readiness then
returns 503. The server does not run migrations by itself.

See [backend setup and configuration](backend/README.md) for settings, testing,
migration workflows, and legacy entry points.

## Repository layout

```text
backend/
  app/
    api/               Thin FastAPI route adapters
    core/              Dependency injection, errors, logging
    config/            Pydantic Settings v2
    database/          SQLAlchemy engine and session lifecycle
    models/            Declarative base / Alembic metadata
    schemas/           Strict HTTP contracts
    services/          Health and system application logic
    repositories/      PostgreSQL health implementation
    main.py            Application factory
    server.py          Canonical Uvicorn runner
  qx/                  Preserved earlier gateway/shared HTTP middleware
  alembic/             Versioned migrations
  tests/               Unit and integration tests
  pyproject.toml
  uv.lock
  Dockerfile
  docker-compose.yml
  .env.example
docs/                  Architecture, historical reports and current contract
.github/workflows/     Quality checks + real PostgreSQL/Compose CI
```

## Quality and phase boundaries

All previous 48 tests are retained; 28 new tests cover backend configuration,
SQLAlchemy, migration and HTTP behavior. The complete 76-test suite was run
against actual PostgreSQL 16.2, not a simulator or fake service.

```sh
cd backend
uv sync --locked
uv run --locked ruff format --check .
uv run --locked ruff check .
uv run --locked mypy
uv run --locked pytest --cov=app --cov=qx --cov-report=term-missing
uv build
```

Without a disposable `TEST_DATABASE_URL`, the six real PostgreSQL tests
are explicitly skipped. See backend README for safe opt-in. CI is configured
to supply real isolated PostgreSQL using generated credentials.

Docker/Compose and hosted CI are configured but could not be run in the
verification environment. The native server and database were actually executed.

- [Current API contract](docs/backend-api.md)
- [Current phase report](docs/backend-foundation.md)
- [Architecture](docs/architecture.md)
- [Engineering rules](AGENTS.md)
- [Historical Phase 0 report](docs/phase-0.md)
- [Historical Phase 1 gateway report](docs/phase-1.md)

Phase 7 requires explicit owner approval.
