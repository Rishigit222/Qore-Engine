from datetime import datetime
from typing import Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.problems import IR

Status = Literal["OPTIMAL", "FEASIBLE", "INFEASIBLE", "UNKNOWN", "TIMEOUT", "ERROR"]


class ComputeRequest(BaseModel):
    decision_id: UUID | None = None
    model_config = ConfigDict(extra="forbid")
    problem_id: UUID
    solver_id: Literal["ortools-cp-sat", "exact-enumeration"] = "ortools-cp-sat"


class Outcome(IR):
    status: Status
    assignment: dict[str, str] | None = None
    objective: int | None = None
    reason: str | None = None

    @model_validator(mode="after")
    def solution_shape(self) -> Self:
        success = self.status in {"OPTIMAL", "FEASIBLE"}
        if (self.assignment is not None) != success or (self.objective is not None) != success:
            raise ValueError("Only successful outcomes have a complete candidate")
        return self


class Execution(IR):
    execution_id: UUID
    problem_id: UUID
    problem_digest: str
    solver_id: str
    solver_version: str
    backend_id: str
    started_at: datetime
    elapsed_seconds: float = Field(ge=0)
    time_limit_seconds: int
    compute_budget: float
    currency: str
    verified: bool
    result: Outcome
