from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field

from app.schemas.executions import ComputeRequest
from app.schemas.problems import IR
from app.schemas.quantum import QuantumRequest, Target

State = Literal["QUEUED", "RUNNING", "COMPLETED", "FAILED", "CANCELLED", "TIMEOUT"]
Submission = ComputeRequest | QuantumRequest


class ClassicalJob(ComputeRequest):
    solver_id: Literal["ortools-cp-sat", "exact-enumeration"] = Field(...)


class QuantumJob(QuantumRequest):
    solver_id: Target = Field(...)


NewJob = Annotated[ClassicalJob | QuantumJob, Field(discriminator="solver_id")]


class Ticket(IR):
    tenant_id: UUID
    user_id: UUID
    job_id: UUID


class Job(IR):
    decision_id: UUID | None = None
    job_id: UUID
    problem_id: UUID
    solver_id: str
    status: State
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    attempts: int
    time_limit_seconds: int
    execution_id: UUID | None
    reason: str | None
