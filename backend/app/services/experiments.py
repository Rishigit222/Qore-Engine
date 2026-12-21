from uuid import UUID

from app.repositories.experiments import Memory
from app.repositories.jobs import Conflict, Jobs, NotFound
from app.schemas.experiments import Experiment
from app.schemas.jobs import Submission
from app.schemas.quantum import QuantumRequest


def require_decision(memory: Memory, body: Submission, digest: str) -> None:
    if body.decision_id is None:
        return
    saved = memory.decision(body.decision_id)
    if saved is None:
        raise NotFound
    decision, options = saved
    if (
        decision.problem_id != body.problem_id
        or decision.problem_digest != digest
        or not any(
            item and item.solver_id == body.solver_id
            for item in (decision.selected, *decision.alternatives)
        )
    ):
        raise Conflict
    if isinstance(body, QuantumRequest) and body.options != options:
        raise Conflict


def detail(memory: Memory, key: UUID) -> Experiment:
    rows = memory.page(1, 0, key=key)
    if not rows:
        raise NotFound
    row = rows[0]
    job = Jobs(memory.repo).get(key) if row.kind == "job" else None
    decision_key = job.decision_id if job else key if row.kind == "decision" else None
    execution_key = (
        job.execution_id if job else key if row.kind in {"execution", "benchmark"} else None
    )
    saved = memory.decision(decision_key) if decision_key else None
    run = memory.repo.get(execution_key) if execution_key else None
    return Experiment(
        **row.model_dump(),
        job=job,
        execution=run,
        decision=saved[0] if saved else None,
        quantum_options=saved[1] if saved else None,
        benchmark=memory.benchmark(key) if row.kind == "benchmark" else None,
    )
