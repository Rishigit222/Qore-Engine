"""Provider-neutral compiler contracts."""

from typing import Literal, Protocol

from pydantic import Field

from app.schemas.documents import CreateDocument
from app.schemas.features import Affinity, Placement, Quantity
from app.schemas.problems import IR, ComputePolicy, Text

Intent = Literal[
    "optimization",
    "constraint_satisfaction",
    "scheduling",
    "graph",
    "scientific",
    "search",
    "ambiguous",
]
Role = Literal["objective", "domain", "constraint", "intent", "unknown"]


class PolicyDraft(IR):
    time_limit_seconds: int | None = Field(default=None, gt=0)
    budget: float | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, pattern="^[A-Z]{3}$")
    max_relative_gap: float = Field(default=0, ge=0, le=1)
    require_feasible: bool = True
    allow_quantum: bool = False
    allow_qpu: bool = False


class CapacityDraft(IR):
    name: Text | None = None
    cpu_millicores: Quantity | None = None
    memory_mib: Quantity | None = None


class WorkloadDraft(CapacityDraft):
    allowed_regions: list[Text] | None = Field(default=None, min_length=1, max_length=100)


class ResourceDraft(CapacityDraft):
    region: Text | None = None


class PlacementDraft(IR):
    workloads: list[WorkloadDraft] | None = Field(default=None, min_length=1, max_length=1000)
    resources: list[ResourceDraft] | None = Field(default=None, min_length=1, max_length=1000)
    affinities: list[Affinity] | None = Field(default=None, max_length=5000)


class RequestText(IR):
    text: Text
    policy: ComputePolicy | PolicyDraft | None = None
    placement: Placement | PlacementDraft | None = None


class Clarification(RequestText):
    answers: list[Text] = Field(default_factory=list, max_length=10)


class Clause(IR):
    quote: Text
    role: Role


class Plan(IR):
    intent: Intent
    clauses: list[Clause] = Field(min_length=1, max_length=32)


class Result(IR):
    provider: str
    status: Literal["compiled", "needs_clarification"]
    plan: Plan
    questions: list[str]
    missing_fields: list[str]
    assumptions: list[str]
    confirmation_required: Literal[True] = True
    problem: CreateDocument | None = None


class Provider(Protocol):
    @property
    def name(self) -> str: ...
    def extract(self, parts: list[str], *, repair: bool) -> object: ...


class ProviderFailure(Exception):
    """Upstream provider unavailable."""


class InvalidRequest(Exception):
    """Input exceeds compiler limits."""


class BadOutput(Exception):
    """Structured output failed validation twice."""
