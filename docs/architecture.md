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

# QX backend architecture

## Decision 0001 — modular monolith first

**Status:** Implemented as the Phase 0 packaging strategy; review at future phases.

Start with one installable Python package, organized into modules with explicit
interfaces and inward-pointing dependencies. Do not distribute modules into
independent services before isolation, throughput or deployment requirements
justify it. This avoids network overhead, distributed transactions and premature
infrastructure complexity while retaining the ability to split workers later.

The original Phase 0 `src/` layout has been consolidated into the requested
`backend/app` and `backend/qx` packages in the revised Phase 1. The previous gateway
is preserved for regression testing; both packages share one locked distribution. QX's future domain types must not depend on FastAPI,
SQLAlchemy, vendor SDKs or worker transports.

## Module boundaries and planned extensions

| Module | Proposed package | Responsibility |
| --- | --- | --- |
| API Gateway | `backend/app/api` (shared `qx.api` boundary) | HTTP transport, lifecycle health, request correlation and errors and authenticated identity |
| Problem Understanding Service | `qx.understanding` | Natural-language to structured problem |
| QX-IR | `qx.ir` | Versioned typed contracts and schema |
| Problem Compiler | `qx.compiler` | Validated representation to executable model |
| Problem Feature Extraction | `qx.features` | Deterministic extraction of problem features |
| Solver Registry | `app.solvers.registry` | Common solver contract and capability registry |
| Adaptive Computational Router | `qx.routing` | Budget/feature/capability-aware selection |
| Classical Solver Engine | `app.solvers.classical` | OR-Tools and classical execution adapters |
| Quantum Solver Engine | `qx.solvers.quantum` | PennyLane and Braket optional adapters |
| Execution Orchestrator | `qx.execution` | Job states, timeouts, cancellation and budgets |
| Candidate Evaluator | `app.services.evaluations` | Independent scoring, batch comparisons and proof bounds |
| Solution Verification Engine | `qx.verification` | Independent feasibility and objective verification |
| Experiment Memory | `app.repositories.experiments` | Decision provenance, linked jobs and account analytics |
| Result Reporting Engine | `qx.reporting` | Evidence-based result and recommendation output |

Cross-layer contracts are introduced in their approved phases, not as speculative
interfaces. In particular, independent verification must not rely solely on
solver claims or reuse a solver's acceptance function.

## Decision 0002 — versioned HTTP transport boundary

**Status:** Implemented in Phase 1.

FastAPI is composed through `qx.api.app.create_app` with process-local lifespan
state and strict HTTP response models. The versioned route prefix is
`/api/v1`. Request IDs, sanitized errors, cache-prevention headers and access
logs are implemented once at the HTTP boundary. The package version and API
contract version are independent.

The public surfaces are process health and local/test documentation only.
Authentication, authorization and deployment perimeter controls are required
before protected operations are added. No computational schemas or services
are implied by this layer. See the [API contract](api-gateway.md).

## Decision 0003 — revised backend foundation with PostgreSQL

**Status:** Implemented under the user's revised Phase 1 scope.

The canonical `backend/app` composition root uses thin HTTP routes, dependency
injection, a system service, a PostgreSQL health repository, and a SQLAlchemy
engine/session lifecycle. PostgreSQL connectivity is validated per readiness probe.
Alembic owns schema versioning; the initial empty domain-schema baseline is
deliberate until business models are approved. The new local Compose file
runs migrations explicitly before starting the backend. The legacy gateway
(`backend/qx/api/app.py`) remains a process-only compatibility entry point.

See the [current backend contract](backend-api.md) and
[revised Phase 1 report](backend-foundation.md). The Phase 2 QX-IR approval gate
is unchanged.

## Planned dependency introduction

| Dependency | Intended phase |
| --- | --- |
| Pydantic and pydantic-settings | Phase 0: settings and foundation |
| FastAPI and ASGI server | Phase 1: API Gateway |
| Pydantic domain schemas | Phase 2: QX-IR |
| AWS Bedrock adapter + local mock | Phase 3: Problem Understanding |
| OR-Tools | Phase 6: Classical Engine |
| Redis or SQS | Phase 9: Orchestrator; select based on deployment and semantics |
| PennyLane, Amazon Braket SDK | Phase 10: optional Quantum Engine |
| SQLAlchemy 2, PostgreSQL driver, Alembic | Revised Phase 1: backend foundation; domain persistence deferred |
| AWS runtime and deployment infrastructure | Phase 15: Production Hardening |

These are planned introduction points, not locked choices for later implementation.
Dependencies specific to vendors, quantum frameworks and persistence are excluded
from the runtime lock until there is an actual module and test suite using
them. That avoids unconditional AWS credentials, transitive SDK/native dependency
conflicts, and falsely implying enabled quantum functionality.

## Planned computational integrity

All future execution results must distinguish algorithm, solver/backend identity,
simulator vs physical hardware, input/model version, actual timing, job/device
provenance and outcome. Never substitute a fabricated metric for missing measured
evidence. A verification and evaluation boundary must prevent unvalidated
optimization solutions from being reported as trustworthy. Every expensive call
must be bounded by a real budget and timeout.

## Phase gates

0. Repository foundation
1. API Gateway
2. QX-IR
3. Problem Understanding
4. Problem Compiler and Feature Extraction
5. Solver Registry
6. Classical Engine
7. Independent Verification
8. Computational Router
9. Execution Orchestrator
10. Quantum Engine (optional)
11. Candidate Evaluation and Benchmarking
12. Experiment Memory
13. Result Reporting
14. QX Cloud
15. Production Hardening

The roadmap is not authorization to execute later phases. Obtain owner approval
after each implementation phase.
