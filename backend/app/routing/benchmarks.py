"""Explicit offline measurements, isolated from recommendation requests."""

import json
from hashlib import sha256
from uuid import UUID, uuid4

from app.compiler.confirmation import require_confirmed
from app.repositories.executions import Executions
from app.repositories.problems import Problems
from app.repositories.routing import Evidence
from app.routing.rules import offers, vector
from app.schemas.documents import StoredDocument
from app.schemas.executions import ComputeRequest
from app.schemas.quantum import Options, QuantumRequest
from app.schemas.routing import Observation
from app.services import classical, quantum
from app.services.problems import ProblemService
from app.solvers.classical import PlacementSolver
from app.solvers.quantum import QuantumSolver
from app.solvers.registry import SolverRegistry


def reviewed(repo: Executions, key: UUID) -> StoredDocument:
    with repo.db.session() as session:
        return require_confirmed(
            ProblemService(Problems(session, repo.tenant_id)), repo.user_id, key
        )


def benchmark(repo: Executions, registry: SolverRegistry, key: UUID) -> list[Observation]:
    doc = reviewed(repo, key)
    batch = uuid4()
    content = doc.model_dump(mode="json", exclude={"metadata", "problem_id", "policy"})
    group = sha256(json.dumps(content, sort_keys=True).encode()).hexdigest()
    rows = []
    for item in offers(registry, doc, Options())[0]:
        solver = registry.resolve(item.solver_id)
        if solver.capabilities.backend.paid:
            continue
        if isinstance(solver, PlacementSolver):
            run = classical.compute(
                repo,
                registry,
                ComputeRequest.model_validate({"problem_id": key, "solver_id": item.solver_id}),
            )
        elif isinstance(solver, QuantumSolver) and solver.mode == "simulator":
            run = quantum.compute(
                repo, registry, QuantumRequest(problem_id=key, solver_id=solver.key)
            )
        else:
            continue
        obs = Observation(
            batch=batch,
            group=group,
            features=vector(doc),
            solver_id=run.solver_id,
            solver_version=run.solver_version,
            backend_id=run.backend_id,
            runtime_seconds=run.elapsed_seconds,
            status=run.result.status,
            verified=run.verified,
            objective=run.result.objective,
            time_limit_seconds=run.time_limit_seconds,
            cost_usd=item.cost_usd,
        )
        Evidence(repo).record(run.execution_id, obs)
        rows.append(obs)
    return rows
