"""Synchronous, bounded local execution on an approved snapshot only."""

from datetime import UTC, datetime
from threading import BoundedSemaphore
from time import monotonic
from uuid import uuid4

from app.compiler.confirmation import fingerprint, require_confirmed
from app.repositories.executions import Executions
from app.repositories.problems import Problems
from app.schemas.executions import ComputeRequest, Execution, Outcome
from app.services.placement_check import verify
from app.services.problems import ProblemService
from app.solvers.classical import MAX_SECONDS, PlacementSolver, Unsupported, check_profile
from app.solvers.registry import SolverRegistry

_slots = BoundedSemaphore(2)


class CapacityExceeded(Exception):
    """No local execution slots remain."""


def compute(
    repo: Executions, registry: SolverRegistry, request: ComputeRequest, *, persist: bool = True
) -> Execution:
    with repo.db.session() as session:
        problems = ProblemService(Problems(session, repo.tenant_id))
        snapshot = require_confirmed(problems, repo.user_id, request.problem_id)
    solver = registry.resolve(request.solver_id)
    if not isinstance(solver, PlacementSolver):
        raise Unsupported
    doc = check_profile(snapshot)
    digest = fingerprint(doc)
    metadata = solver.capabilities
    if not _slots.acquire(blocking=False):
        raise CapacityExceeded
    started = datetime.now(UTC)
    start = monotonic()
    verified = False
    try:
        result = solver.solve(doc.model_copy(deep=True))
        if result.assignment is not None:
            verified = verify(doc, result)
            if not verified:
                result = Outcome(status="ERROR", reason="verification_failed")
    except Unsupported:
        raise
    except Exception:
        result = Outcome(status="ERROR", reason="solver_failure")
    finally:
        _slots.release()
    value = Execution(
        execution_id=uuid4(),
        problem_id=doc.problem_id,
        problem_digest=digest,
        solver_id=metadata.id,
        solver_version=metadata.version,
        backend_id=metadata.backend.id,
        started_at=started,
        elapsed_seconds=monotonic() - start,
        time_limit_seconds=min(doc.policy.time_limit_seconds, MAX_SECONDS),
        compute_budget=doc.policy.budget,
        currency=doc.policy.currency,
        verified=verified,
        result=result,
    )
    if persist:
        repo.save(value)
    return value
