from threading import BoundedSemaphore
from uuid import UUID

from app.compiler.confirmation import require_confirmed
from app.repositories.executions import Executions
from app.repositories.problems import Problems
from app.schemas.quantum import QuantumExecution, QuantumRequest
from app.services.problems import ProblemService
from app.solvers.quantum import QuantumSolver
from app.solvers.registry import SolverRegistry, SolverUnavailable

_slots = BoundedSemaphore(2)


def compute(
    repo: Executions,
    registry: SolverRegistry,
    request: QuantumRequest,
    *,
    persist: bool = True,
    job_id: UUID | None = None,
) -> QuantumExecution:
    with repo.db.session() as session:
        service = ProblemService(Problems(session, repo.tenant_id))
        snapshot = require_confirmed(service, repo.user_id, request.problem_id)
    solver = registry.resolve(request.solver_id)
    if not isinstance(solver, QuantumSolver) or not _slots.acquire(blocking=False):
        raise SolverUnavailable
    try:
        opts = request.options
        if "seed" not in opts.model_fields_set and snapshot.metadata.seed is not None:
            opts = opts.model_copy(update={"seed": snapshot.metadata.seed % 2**32})
        value = solver.solve(snapshot, options=opts, job_id=job_id)
    finally:
        _slots.release()
    if persist:
        repo.save(value)
    return value
