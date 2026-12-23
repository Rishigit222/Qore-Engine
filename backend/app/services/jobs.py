"""Authenticate and check the confirmed policy both at intake and execution."""

from time import sleep
from uuid import uuid4

from pydantic import TypeAdapter

from app.compiler.confirmation import fingerprint
from app.core.dependencies import Dependencies
from app.models.auth import Account
from app.quantum.maxcut import graph_for
from app.repositories.executions import Executions
from app.repositories.experiments import Memory
from app.repositories.jobs import Jobs, NotFound
from app.routing.benchmarks import reviewed
from app.schemas.executions import ComputeRequest, Execution
from app.schemas.jobs import Job, NewJob, Submission, Ticket
from app.schemas.quantum import Options, QuantumRequest
from app.services import classical, quantum
from app.services.experiments import require_decision
from app.solvers.classical import PlacementSolver, Unsupported
from app.solvers.quantum import QuantumSolver
from app.solvers.registry import SolverUnavailable


class DispatchError(Exception):
    """Ticket may be retried with the same key."""


def validate(repo: Executions, deps: Dependencies, body: Submission) -> tuple[str, int]:
    doc = reviewed(repo, body.problem_id)
    solver = deps.solvers.resolve(body.solver_id)
    if isinstance(body, ComputeRequest):
        if not isinstance(solver, PlacementSolver) or isinstance(
            solver.assess(doc, Options()), str
        ):
            raise Unsupported
    else:
        if not isinstance(solver, QuantumSolver):
            raise SolverUnavailable
        graph_for(doc, body.options.qubits)
        if not doc.policy.allow_quantum or (
            solver.mode == "qpu" and isinstance(solver.assess(doc, body.options), str)
        ):
            raise PermissionError
        if "seed" not in body.options.model_fields_set and doc.metadata.seed is not None:
            body.options = body.options.model_copy(update={"seed": doc.metadata.seed % 2**32})
    digest = fingerprint(doc)
    require_decision(Memory(repo), body, digest)
    return digest, min(doc.policy.time_limit_seconds, 60)


def reservation(body: Submission, deps: Dependencies) -> int:
    if isinstance(body, QuantumRequest) and body.solver_id == "braket":
        config = deps.controls.config
        return config.braket_task_microusd + body.options.shots * config.braket_shot_microusd
    return 0


def submit(repo: Executions, deps: Dependencies, body: Submission, key: str | None) -> Job:
    digest, limit = validate(repo, deps, body)
    if body.solver_id == "braket" and not key:
        raise Unsupported
    jobs = Jobs(repo)
    cost = reservation(body, deps)
    if body.solver_id == "braket":
        with repo.db.session() as session:
            actor = session.get(Account, (repo.tenant_id, repo.user_id))
            if not actor or not actor.active or actor.role != "admin" or not cost:
                raise PermissionError
    job = jobs.create(body, key or str(uuid4()), digest, limit, cost=cost, cap=deps.controls.cap)
    if job.status == "QUEUED":
        ticket = Ticket(tenant_id=repo.tenant_id, user_id=repo.user_id, job_id=job.job_id)
        try:
            return jobs.dispatch(job.job_id, lambda: deps.queue.publish(ticket))
        except Exception:
            raise DispatchError from None
    return job


def process(deps: Dependencies, ticket: Ticket) -> None:
    if deps.tenant_pin and deps.tenant_pin != ticket.tenant_id:
        return
    repo = Executions(deps.database, ticket.tenant_id, ticket.user_id)
    jobs = Jobs(repo)
    key = ticket.job_id
    while True:
        try:
            row = jobs.claim(key)
        except NotFound:
            return
        if row is None:
            return
        try:
            body = TypeAdapter(NewJob).validate_python(
                {**row.payload, "decision_id": row.decision_id}
            )
            digest, limit = validate(repo, deps, body)
            if (
                reservation(body, deps) > min(row.reserved_microusd, deps.controls.cap)
                or digest != row.digest
                or limit != row.time_limit_seconds
                or body.solver_id != row.solver_id
            ):
                raise PermissionError
            result: Execution
            if isinstance(body, QuantumRequest):
                result = quantum.compute(repo, deps.solvers, body, persist=False, job_id=key)
            else:
                result = classical.compute(repo, deps.solvers, body, persist=False)
        except classical.CapacityExceeded:
            if jobs.retry_capacity(key):
                sleep(0.1 * row.attempts)
                continue
            return
        except Exception:
            jobs.finish(key, None)
            return
        jobs.finish(key, result)
        return
