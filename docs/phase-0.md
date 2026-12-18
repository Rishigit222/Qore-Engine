# Phase 0 completion report

**Scope:** Repository foundation only
**Package version:** 0.1.0

## Repository inspection

The selected workspace contained no project files, repository or applicable
repository-level engineering instructions. Python 3.12.16, uv 0.13.15 and Git
were available; Docker/Podman were not installed. The foundation was created in
a new directory, without modifying any pre-existing project code.

## Implementation

- A typed, installable Python package using the `src/` layout and Pydantic v2.
- Frozen settings validated from the process environment and an explicitly
  selected dotenv file; default values are local-only and invalid values fail.
- A working `qx-config` / `python -m qx` configuration diagnostic with a
  non-secret output allowlist and nonzero exit status for invalid configuration.
- Locked runtime and development dependencies, strict mypy, Ruff formatting
  and linting, pytest and branch-aware coverage enforcement.
- Unit tests and real, bounded subprocess integration tests.
- CI workflow configured for Python 3.12/3.13/3.14 and a container smoke test.
- A multi-stage, non-root, runtime-only Docker diagnostic image definition.
- Engineering rules, module boundaries, dependency plan and cross-platform setup
  instructions.

No external API, database, queue or quantum service is initialized. No service
credentials or mock adapters are required in this phase.

## Files

| Path | Purpose |
| --- | --- |
| `pyproject.toml`, `uv.lock` | Package metadata, pinned resolved dependencies and quality configuration |
| `src/qx/__init__.py`, `src/qx/py.typed` | Package and PEP 561 typing marker |
| `src/qx/config.py` | Strict, immutable settings and explicit dotenv loading |
| `src/qx/cli.py`, `src/qx/__main__.py` | Configuration diagnostic entry points |
| `tests/conftest.py` | Environment isolation for tests |
| `tests/unit/test_config.py` | Settings validation and precedence tests |
| `tests/unit/test_cli.py` | Diagnostic behavior and input-redaction tests |
| `tests/integration/test_config_entrypoint.py` | Real process entry point and exit status checks |
| `.github/workflows/quality.yml` | Quality and Docker workflow |
| `Dockerfile`, `.dockerignore` | Non-root diagnostic container and restricted build context |
| `Makefile` | Convenient local quality targets |
| `.gitignore`, `.env.example`, `.editorconfig` | Source hygiene and local configuration template |
| `README.md`, `AGENTS.md`, `docs/architecture.md`, `docs/phase-0.md` | Setup, engineering protocol, architectural boundaries and phase report |

## Actual verification

Executed in the available Linux/Python 3.12.16 environment. The lock resolved
22 package records, including the project and resolved alternatives, and
`uv sync --locked` installed 21 packages including development dependencies.

| Check | Observed result |
| --- | --- |
| `uv lock --check` | Passed |
| `uv sync --locked` | Passed |
| `ruff format --check .` | Passed |
| `ruff check .` | Passed |
| `mypy` (strict) | Passed; no issues in 8 source/test files |
| `pytest --cov=qx --cov-report=term-missing` | 23 passed (19 unit, 4 integration) |
| Branch-aware coverage | 97.78%, above the 90% gate |
| `uv build` | Passed; source distribution and wheel built |
| Wheel content and ZIP integrity | Passed; the wheel includes all four Python modules and `py.typed` |
| `qx-config`, explicit example dotenv, module version | Passed |
| Separate `uv sync --locked --no-dev --no-editable` | Passed; installed package ran and pytest was absent |

The initial lint run flagged the intentionally invalid test input's name, mypy
flagged a deliberate frozen-settings assignment, and coverage initially omitted
subprocess execution. Those were corrected without weakening the quality
threshold; the passing run enabled subprocess coverage. The remaining
uncovered branch is the non-entry-point branch of `qx.__main__`.

Settings/diagnostic coverage is **not** a measurement of solver quality,
optimization performance or quantum advantage. No computational benchmarks
have been run.

## Limitations and decisions

- Phase 0 contains a diagnostic, not a functioning API or optimization engine.
- The Dockerfile and GitHub Actions workflow are authored but not executed here.
  No Docker/Podman executable is available, no remote repository was configured,
  and Python 3.13/3.14 CI execution has not been observed.
- Dependencies are intentionally introduced only as their implementing phases
  arrive. FastAPI, SQLAlchemy, Alembic, PostgreSQL, Redis/SQS, OR-Tools,
  PennyLane, Braket and Bedrock are not installed by this phase.
- The log-level setting is validated but does not yet configure application logs.
- Docker base images use version tags, not immutable digests. Production
  security auditing, image provenance and deployment hardening are pending.
- No production database schema, migration or cloud operation was introduced.

## Next approval gate

Phase 0 is complete subject to the documented environment-specific verification
limits. Do not start Phase 1 (API Gateway) until the owner explicitly approves.
