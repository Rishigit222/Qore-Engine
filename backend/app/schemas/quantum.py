from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictBool

from app.schemas.executions import Execution
from app.schemas.problems import IR

Target = Literal["pennylane-qaoa", "braket-mock", "braket"]
Mode = Literal["simulator", "mock", "qpu"]


class Options(IR):
    qubits: int | None = Field(default=None, ge=2, le=10)
    depth: int = Field(default=1, ge=1, le=4)
    optimizer: Literal["random_search", "coordinate_search"] = "coordinate_search"
    evaluations: int = Field(default=12, ge=1, le=64)
    shots: int = Field(default=256, ge=1, le=4096)
    seed: int = Field(default=0, ge=0, le=4294967295)
    allow_paid: StrictBool = False
    max_cost_usd: float | None = Field(default=None, gt=0, le=10000)


class QuantumRequest(BaseModel):
    decision_id: UUID | None = None
    model_config = ConfigDict(extra="forbid")
    problem_id: UUID
    solver_id: Target = "pennylane-qaoa"
    options: Options = Field(default_factory=Options)


class Device(IR):
    solver_id: Target
    backend_id: str
    mode: Mode
    available: bool
    paid: bool
    max_qubits: int
    reason: str | None


class Qubo(IR):
    nodes: list[str]
    diagonal: list[int]
    interactions: list[tuple[int, int, int]]


class Baseline(IR):
    method: Literal["exact-enumeration"] = "exact-enumeration"
    optimum: int
    bits: str
    elapsed_seconds: float = Field(ge=0)


class Details(IR):
    mode: Mode
    options: Options
    qubits: int
    qubo: Qubo
    baseline: Baseline | None = None
    absolute_gap: int | None = None
    angles: list[float] | None = None
    device_arn: str | None = None
    task_arn: str | None = None
    estimated_cost_usd: float | None = None
    simulator_version: str | None = None
    braket_sdk_version: str | None = None


class QuantumExecution(Execution):
    quantum: Details
