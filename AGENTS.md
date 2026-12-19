# Project QX engineering rules

Project QX is a hybrid computational intelligence platform, initially serving
cloud infrastructure optimization and MSP operations.

## Scope and process

1. Inspect the repository and applicable instructions before modifying code.
2. Identify dependencies and conflicts; plan the explicitly approved phase.
3. Implement only that phase; do not overwrite working code without inspection.
4. Add unit and integration tests, update documentation, run formatting, linting,
   strict type checking and tests, and fix failures.
5. Report changed files, actual verification results and known limitations.
6. Stop and obtain owner approval before beginning the next phase.

Do not present placeholders, simulated outcomes or unexecuted checks as working
features. Document any external service mock explicitly as a mock.

## Technical rules

- Python 3.12+, strict typing, Pydantic v2 validation, modular boundaries.
- Every solver must implement one common interface when solver work begins.
- Quantum execution must be optional and independently configurable.
- Never label a quantum simulator as physical QPU hardware. Never fabricate
  execution time, quantum advantage, optimization outcomes or benchmark metrics.
- Compare quantum approaches against classical baselines.
- Enforce execution budgets and timeouts for expensive computations.
- Validate every returned optimization solution independently.
- Record actual execution metadata, configurations and solver provenance.
- Never automatically perform destructive cloud operations.
- Use environment variables or AWS Secrets Manager for secrets; never commit them.
- Use Alembic migrations for schema changes; never manually alter production schemas.
- Use a documented mock adapter for local work when an external service requires
  credentials. The local PostgreSQL integration uses a real database; test-only fake repositories are explicitly labeled.

## Quality checks

```sh
cd backend
uv sync --locked
uv run --locked ruff format --check .
uv run --locked ruff check .
uv run --locked mypy
uv run --locked pytest --cov=app --cov=qx --cov-report=term-missing
uv build
```

The canonical composition root is `backend/app/main.py`. The original gateway
is retained in `backend/qx` for compatibility and regression testing. Use
`qx-serve` for the database-aware gateway. Real PostgreSQL tests require an
explicit disposable loopback `TEST_DATABASE_URL` (database name ending in
`_test`); never point them at a real application database.

## GitHub publication

Canonical remote: https://github.com/Rishigit222/Qore-Engine

After every owner-approved implementation phase, inspect the remote and local
working tree, pass the required quality gates, commit the code, tests, migrations,
lockfiles and documentation, then push the verified changes to the canonical
repository. Preserve existing remote history and frontend code; never force-push.
Resolve conflicts safely or request the owner's guidance. Do not commit or push
credentials, populated dotenv files, local environments, caches, or build
artifacts. If authentication, permissions, or branch protection prevent a push,
report the blocker and the local commit instead of claiming publication. Confirm
the remote branch and commit after each successful push, then wait for approval
before starting the next phase.
