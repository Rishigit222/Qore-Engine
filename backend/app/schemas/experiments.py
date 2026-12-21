from datetime import datetime
from typing import Literal
from uuid import UUID

from app.schemas.executions import Execution
from app.schemas.jobs import Job
from app.schemas.problems import IR
from app.schemas.quantum import Options, QuantumExecution
from app.schemas.routing import Decision, Observation

Kind = Literal["decision", "job", "benchmark", "execution"]


class Summary(IR):
    experiment_id: UUID
    kind: Kind
    problem_id: UUID
    problem_digest: str
    created_at: datetime
    solver_id: str | None


class Experiment(Summary):
    schema_version: Literal["1.0.0"] = "1.0.0"
    decision: Decision | None = None
    quantum_options: Options | None = None
    job: Job | None = None
    execution: QuantumExecution | Execution | None = None
    benchmark: Observation | None = None


class RoutingMetrics(IR):
    strategy: str
    rules_version: str
    model_version: UUID | None
    selected_solver: str | None
    decisions: int
    linked_jobs: int
    selected_jobs: int
    completed: int
    failed: int
    cancelled: int
    timed_out: int
    runtime_pairs: int
    runtime_mae_seconds: float | None


class BenchmarkMetrics(IR):
    solver_id: str
    solver_version: str
    backend_id: str
    observations: int
    verified: int
    errors: int
    timeouts: int
    mean_runtime_seconds: float
