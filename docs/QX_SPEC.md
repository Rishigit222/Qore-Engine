# Project QX engineering specification

QX turns a natural-language cloud optimization request into a validated
problem, selects a compatible solver, runs it within a budget and independently
checks the result. The following is the target scope. It does not advertise
unimplemented endpoints as available. See the running development OpenAPI
document at /openapi.json for the current HTTP contract.

## Delivery rules

Use Python 3.12+, FastAPI, Pydantic v2, SQLAlchemy, Alembic, PostgreSQL,
Docker Compose and pytest. Use Redis for queued work when implemented.
Scope every user-data table and query by tenant. Keep secrets out of code.
No autonomous destructive cloud actions. Require explicit confirmation before
solving. Keep measured results, estimates, simulation and hardware separate.
Preserve provenance and bound paid work. Update OpenAPI, migrations, tests
and guides with each approved phase. Run formatting, lint, type checks and
the PostgreSQL suite. Verify publication and wait for the next approval.

## Current foundation

1. Backend gateway with health, readiness, version information, configuration,
   structured logs, centralized error handling and CI.
2. [QX-IR](qx-ir.md) with versioned variables, objectives, constraints,
   placement resources, metadata and policy. POST and GET /api/v1/problems,
   GET /api/v1/problems/{problem_id}. The UUID comes from the server. Both
   problem and feature tables carry tenant_id. Scope comes from an authenticated account.
3. [Compiler](compiler.md) with provider abstraction, Bedrock and a local mock.
   POST /api/v1/compiler/parse, /validate and /clarify. Validate all documents,
   ask for missing facts and never invent numerical inputs. Return missing_fields,
   questions, assumptions and confirmation_required. Accept supplied placement
   for 1.1.0. POST /api/v1/compiler/confirm binds explicit review to the
   tenant, user, problem and document digest. All future execution must load
   the reviewed document via require_confirmed before solving.
4. [Features](features.md) at POST /api/v1/problems/{problem_id}/features.
   Extract deterministic versioned structure, size, sparsity, interactions
   and optional cloud placement metrics without an LLM.

## [Authentication and tenant identity](auth.md)

- Implemented POST /api/v1/auth/login,
  POST /api/v1/auth/logout and GET /api/v1/auth/me with FastAPI and pwdlib,
  secure HttpOnly cookies, CSRF protection and authenticated tenant scope.

## [Phase 5 solver registry](solvers.md)

Authenticated GET /api/v1/solvers exposes planned IDs as unavailable.
Implemented adapters declare version, input schema, supported problem and
variable types, backend and hardware, limits, cost and quality estimation
support and independent verification needs. Register adapters without
changing routes. Phase 6 supplies two executable CPU adapters.

## [Phase 6 classical execution](classical.md)

- Classical placement with OR-Tools CP-SAT, CPU, memory, region, assignment,
  cost and time limits. Exact enumeration provides a second method for small cases.
  Deterministic feasible and infeasible datasets are in backend/examples. POST /api/v1/compute/classical and GET /api/v1/executions/{id}.
  Outcomes are OPTIMAL, FEASIBLE, INFEASIBLE, UNKNOWN, TIMEOUT and ERROR.

## [Phase 7 quantum execution](quantum.md)

PennyLane QAOA simulator for small Max-Cut with QUBO, configurable
  qubits, depth, optimizer and shots. Separate Braket backend and mock, paid
  opt-in, cost caps and classical baselines. POST /api/v1/compute/quantum
  and GET /api/v1/quantum/devices.

## [Phase 8 adaptive computational router](routing.md)

POST /api/v1/router/decide. Start with labeled compatibility and budget
  rules. Build benchmark storage and a runner before training LightGBM or
  XGBoost with sufficient records. Rank quality, runtime, cost and reliability.
  Report alternatives, rationale, uncertainty and quantum suitability.
  Version retraining and compare against fixed rules on held-out data.

## [Phase 9 execution orchestrator](jobs.md)

POST and GET /api/v1/jobs, GET /api/v1/jobs/{id}, POST /api/v1/jobs/{id}/cancel.
  Redis workers, SQS and Step Functions adapters. Use QUEUED, RUNNING,
  COMPLETED, FAILED, CANCELLED and TIMEOUT. Return 202 with job IDs for
  compute requests. Enforce budgets, idempotency and safe retries.

## [Phase 10 candidate evaluator](evaluations.md)

POST /api/v1/evaluations. Independently check constraints and objectives
  including misleading submissions. Distinguish feasible, best found and proven optimal.

## [Phase 11 experiment memory](experiments.md)

GET /api/v1/experiments, /api/v1/experiments/{id}, /api/v1/analytics/routing
  and /api/v1/analytics/benchmarks. Store predictions, observations, failures
  and versions. Require explicit consent for cross-tenant training.

## [Phase 12 production infrastructure and security](production.md)

Harden authentication, roles, audit, rate limits, secrets, metering and
  cost caps. Add OpenTelemetry, CloudWatch and Terraform for ECS Fargate,
  PostgreSQL, SQS and S3. Require encryption, least privilege and read-only
  access to customer infrastructure.
