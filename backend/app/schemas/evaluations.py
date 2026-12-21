"""Wire contracts for independent checks of QX candidates."""

from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.schemas.executions import Status
from app.schemas.problems import IR

Label = Annotated[str, StringConstraints(min_length=1, max_length=1024)]


class Submitted(IR):
    assignment: dict[Label, Label] = Field(max_length=1000)
    objective: int | None = Field(default=None, ge=-(2**63), le=2**63 - 1)
    status: Literal["FEASIBLE", "OPTIMAL"] | None = None


class Reference(BaseModel):
    model_config = ConfigDict(extra="forbid")
    execution_id: UUID


class EvaluationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    problem_id: UUID
    candidates: list[Submitted | Reference] = Field(min_length=1, max_length=32)


Violation = Literal[
    "no_assignment",
    "assignment_keys",
    "unknown_resource",
    "region",
    "cpu",
    "memory",
    "affinity",
    "anti_affinity",
    "linear_constraint",
    "nonbinary",
    "objective_mismatch",
]


class Assessment(IR):
    index: int
    execution_id: UUID | None
    claimed_status: Status | None
    claimed_objective: int | None
    recomputed_objective: int | None
    violations: list[Violation]
    feasible: bool
    accepted: bool
    best_found: bool
    proven_optimal: bool


class Evaluation(IR):
    schema_version: Literal["1.0.0"] = "1.0.0"
    problem_id: UUID
    problem_digest: str
    direction: Literal["minimize", "maximize"]
    objective_bound: int
    bound_method: Literal["independent_assignment_minima", "edge_disjoint_triangles"]
    best_objective: int | None
    candidates: list[Assessment]
