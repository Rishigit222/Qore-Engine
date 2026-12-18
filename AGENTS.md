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
  credentials. No external service mock adapters are needed in Phases 0–1.

## Quality checks

```sh
uv sync --locked
uv run --locked ruff format --check .
uv run --locked ruff check .
uv run --locked mypy
uv run --locked pytest --cov=qx --cov-report=term-missing
uv build
```
