# Project QX — Backend

**Phase 0: repository foundation.** QX is a planned backend-agnostic computational
intelligence platform. The first product, QX Cloud, will address cloud infrastructure
optimization and MSP operations.

This repository currently provides a typed, validated local configuration, a
configuration diagnostic, packaging, tooling, CI and tests. It does **not** execute
optimization problems, start an HTTP server, connect to databases or contact AWS.

## Requirements

- Python 3.12 or newer (local validation performed on 3.12; CI is configured for
  3.12, 3.13 and 3.14).
- [uv](https://docs.astral.sh/uv/) 0.13.15 (used to generate the dependency lock).
- Git.
- Docker (optional, for the diagnostic container).

## Quick start

From the project directory, on Windows PowerShell, macOS or Linux:

```sh
uv sync --locked
uv run --locked qx-config
```

The command prints the validated, non-secret configuration as JSON and exits.
It returns status 2 on configuration validation failure. A successful diagnostic
does not indicate that any external service is healthy.

For an explicit local dotenv file, copy the example:

```powershell
Copy-Item .env.example .env
uv run --locked qx-config --env-file .env
```

On macOS/Linux use `cp .env.example .env` instead. The dotenv path is optional and
must be explicitly provided. Without it, only process environment and defaults
are read. Process environment overrides a supplied dotenv file. The dotenv file
is for QX settings only; unknown entries produce a validation failure. Unrelated
process environment variables are ignored by the settings loader.

| Setting | Default | Allowed values |
| --- | --- | --- |
| `QX_ENVIRONMENT` | `local` | `local`, `test`, `staging`, `production` |
| `QX_LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL` |

Values are case-sensitive; setting names are case-insensitive. Missing settings
use their defaults; empty or invalid values fail validation. The log level is a
configuration field, not yet a configured application logging subsystem.

Do not place credentials in source code, `.env.example`, container layers or
diagnostic output. Future service credentials will use environment variables or
AWS Secrets Manager/role-based AWS credential resolution. No service credentials
are needed in Phase 0.

## Quality checks

```sh
uv run --locked ruff format --check .
uv run --locked ruff check .
uv run --locked mypy
uv run --locked pytest --cov=qx --cov-report=term-missing
uv build
```

Ruff is the formatter/linter, mypy runs in strict mode, and pytest exercises unit
and subprocess-level integration tests. The configured branch coverage gate
is 90%. On systems with Make, `make check` combines the four quality checks.
To apply formatting: `uv run --locked ruff format .`.

Commit the updated `uv.lock` whenever dependencies change. Use `uv lock` to
resolve dependency changes and repeat the quality checks. Use `uv sync --locked`
rather than silently upgrading dependencies.

## Docker

```sh
docker build -t qx-foundation:0.1.0 .
docker run --rm -e QX_ENVIRONMENT=test qx-foundation:0.1.0
```

The image is a non-root, runtime-only **configuration diagnostic** that exits.
It does not expose ports, run APIs or provision infrastructure. Docker Compose
and PostgreSQL/Redis services will be introduced alongside modules that actually
use them rather than running idle services during Phase 0.

## Project structure

```text
src/qx/                     Installable, typed Python package
  config.py                 Validated foundation settings
  cli.py                    Configuration diagnostic
  __main__.py               python -m qx entry point
tests/unit/                 Configuration and diagnostic unit tests
tests/integration/          Real subprocess integration tests
docs/                       Architecture, engineering decisions, phase report
.github/workflows/          Automated quality checks and container smoke tests
```

See [architecture](docs/architecture.md), [engineering protocol](AGENTS.md) and
[Phase 0 verification](docs/phase-0.md) for the plan, constraints and actual
verification results.

## Development phases

Only Phase 0 is implemented. Phase 1 (API Gateway) requires explicit owner
approval before work can start. No module is represented as implemented until
its real behavior and tests exist.
