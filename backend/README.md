# Project QX v0.17.0 — Production infrastructure and security

See the [production runbook](../docs/production.md) for roles, limits and AWS setup.
See the [specification](../docs/QX_SPEC.md), [QX-IR and migration guide](../docs/qx-ir.md),
[compiler](../docs/compiler.md) and [feature extraction](../docs/features.md).
Authenticated GET /api/v1/solvers exposes the [solver registry](../docs/solvers.md).
See [classical execution](../docs/classical.md) for CP-SAT and exact enumeration.
See [quantum execution](../docs/quantum.md) for Max-Cut, device discovery and paid-run controls.
See [routing](../docs/routing.md) for solver recommendations and offline benchmarks.
Compute requests now return HTTP 202. See [jobs and workers](../docs/jobs.md) for polling and retries.
Use [candidate evaluation](../docs/evaluations.md) to check objectives and compare assignments.
See [experiment memory](../docs/experiments.md) for linked predictions, observations and consent.
Apply 0012_security and follow the [authentication guide](../docs/auth.md) to provision
accounts. Problem, compiler and solver routes require authenticated sessions.
Explicit confirmation is required before each distinct problem can be solved.

The following Phase 1 notes describe the previous release and setup.

# Project QX backend — v0.3.0

The canonical FastAPI package is `app`; `qx` contains the preserved Phase 0/1
gateway and shared HTTP middleware. Run commands in this directory.

## Environment configuration

Copy `.env.example` to `.env`, then populate required values. Never commit the
populated file. Process environment overrides explicitly loaded dotenv values.
No implicit dotenv loading occurs in the Pydantic settings factory. Compose
uses its local dotenv mechanism to pass validated settings to containers.

| Environment variable | Default | Description |
| --- | --- | --- |
| QX_ENVIRONMENT | local | local, test, staging, production |
| QX_LOG_LEVEL | INFO | DEBUG, INFO, WARNING, ERROR, CRITICAL |
| QX_DB_HOST | 127.0.0.1 | PostgreSQL hostname (Compose overrides to postgres) |
| QX_DB_PORT | 5432 | PostgreSQL port, 1–65535 |
| QX_DB_NAME | required | PostgreSQL database name |
| QX_DB_USER | required | PostgreSQL user |
| QX_DB_PASSWORD | required | Nonblank secret (excluded from settings repr) |
| QX_DB_SSLMODE | disable | disable, require, verify-ca, verify-full |
| QX_DB_SSLROOTCERT | unset | Optional trusted CA file path |
| QX_DB_CONNECT_TIMEOUT_SECONDS | 3 | Driver connection timeout, 1–30 s |
| QX_DB_STATEMENT_TIMEOUT_MS | 3000 | Statement/lock timeout, 100–30000 ms |
| QX_DB_POOL_TIMEOUT_SECONDS | 3 | Pool wait timeout, 1–30 s |

Staging and production require explicit `QX_DB_SSLMODE=verify-full` and the
appropriate trusted CA configuration; docs are disabled. The developer Compose
stack intentionally sets SSL mode to disable on the private container network
and must not be used as a production configuration. Staging/production also
require suitable deployment security and least-privilege database roles. The
local PostgreSQL image's bootstrap user is for local development only.

Credentials are injected via environment variables; use AWS Secrets Manager or a
deployment secret-injection system in future deployments. Docker administrators
can inspect container environments, so local Compose is not a secret vault.
Use a URL-safe generated password for easy dotenv/Compose handling. SQLAlchemy
constructs the database URL with `URL.create`, not string concatenation.

## Startup

### Compose (database, migration and backend)

```sh
docker compose up --build -d
docker compose ps
```

Set required credentials first. The one-shot `migrate` service waits for
PostgreSQL, runs `alembic upgrade head`, and must succeed before the backend starts.
The named database volume persists. Host ports 5432 and 8000 are loopback-only;
adjust the Compose host port mappings if these ports are already occupied.

### Native Python server

With PostgreSQL already running:

```sh
uv sync --locked
uv run --locked --env-file .env alembic upgrade head
uv run --locked qx-serve --env-file .env
```

The server exposes the three requested routes, with local/test Swagger at
http://127.0.0.1:8000/docs . No external connection is required for liveness;
readiness checks a live authenticated database connection and executes `SELECT 1`.

Use `qx-serve --help` for host/port overrides. For direct ASGI use, the factory is
`app.main:create_app`; prefer the runner, which disables raw Uvicorn access logs,
forwarded-header trust, WebSockets and server-identification headers.

## Migrations

The baseline `0001_foundation` intentionally has **no business tables**. Alembic
creates its actual version table, and the shared SQLAlchemy declarative metadata
is ready for future approved schema changes. No `create_all` is called on startup.
Do not modify production schemas manually.

```sh
uv run --locked --env-file .env alembic current
uv run --locked --env-file .env alembic upgrade head
uv run --locked alembic upgrade head --sql
```

Offline SQL generation does not need database credentials; online migrations
do. Revision generation uses `alembic revision --autogenerate -m "description"`
only after approved models are implemented. Review generated migrations,
including imports and typing, before committing. The source distribution
contains migration assets; the wheel contains the app and legacy package
and is deployed with the repository's migration assets (as in the Dockerfile).

## Testing

```sh
uv run --locked ruff format --check .
uv run --locked ruff check .
uv run --locked mypy
uv run --locked pytest --cov=app --cov=qx --cov-report=term-missing
uv build
```

The branch-aware coverage threshold remains 90%. Without a real database,
six tests marked `postgres` skip with a stated reason. For full integration
testing, provision a **disposable** local database whose name ends in `_test`
(e.g. qx_test), then set `TEST_DATABASE_URL` to a SQLAlchemy
`postgresql+psycopg://user:password@127.0.0.1:port/database_test` URL using the
actual generated credentials. URL-encode special characters in the DSN. This
example is a format, not usable credentials. Keep the DSN private.

The tests explicitly check loopback, scheme, database suffix and credentials.
They upgrade, downgrade and re-upgrade the initial migration; never target
a production or valuable database. CI provisions a temporary PostgreSQL using
generated credentials, not committed secrets.

```sh
uv run --locked pytest --cov=app --cov=qx --cov-report=term-missing
```

Only unit/ASGI tests use a clearly labeled fake HealthRepository or runner test
double. Real database integration, migrations and HTTP subprocess tests use
PostgreSQL itself. No fake is selected by the canonical application.

## Legacy commands

`qx-config` / `python -m qx` remain the original two-setting diagnostic, not a
database configuration diagnostic. Do not pass the full backend dotenv file
to the legacy diagnostic (its strict schema intentionally rejects extra keys).
`qx-legacy-serve` launches the previous process-only gateway and is retained
solely for compatibility and regression testing. Use `qx-serve` for the canonical,
database-aware backend; never confuse legacy process readiness with DB readiness.
