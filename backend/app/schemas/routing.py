from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.executions import Status
from app.schemas.problems import IR
from app.schemas.quantum import Options


class RouteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    problem_id: UUID
    quantum_options: Options = Field(default_factory=Options)


class Prediction(IR):
    quality: float | None = Field(default=None, ge=0, le=1)
    runtime_seconds: float | None = Field(default=None, ge=0)
    reliability: float | None = Field(default=None, ge=0, le=1)
    uncertainty: float | None = Field(default=None, ge=0, le=1)


class Candidate(IR):
    solver_id: str
    solver_version: str
    backend_id: str
    cost_usd: float = Field(ge=0)
    time_limit_seconds: int
    rationale: str
    prediction: Prediction = Field(default_factory=Prediction)
    score: float | None = None


class Decision(IR):
    decision_id: UUID
    problem_id: UUID
    problem_digest: str
    strategy: Literal["rule_based", "lightgbm"]
    rules_version: Literal["1.0.0"] = "1.0.0"
    model_version: UUID | None
    selected: Candidate | None
    alternatives: list[Candidate]
    excluded: dict[str, str]
    explanation: str
    quantum_suitable: bool


class Observation(IR):
    batch: UUID
    group: str
    solver_id: str
    solver_version: str
    backend_id: str
    features: list[float]
    runtime_seconds: float = Field(ge=0)
    status: Status
    verified: bool
    objective: int | None
    time_limit_seconds: int
    cost_usd: float
    schema_version: Literal["1.0.0"] = "1.0.0"


class TrainingGrant(IR):
    tenant_id: UUID
    user_id: UUID
    grant_id: UUID


class Artifact(IR):
    grant: TrainingGrant | None = None
    version: UUID
    schema_version: Literal["1.0.0"] = "1.0.0"
    library: str
    signatures: list[str]
    minimum: list[float]
    maximum: list[float]
    training_groups: int
    holdout_groups: int
    baseline_score: float
    model_score: float
    errors: dict[str, float]
    trees: dict[str, list[str]]
    batches: list[UUID]
