"""Provider-neutral contracts for solver authors and API consumers."""

from abc import ABC, abstractmethod
from collections.abc import Callable
from typing import Annotated, Literal, Self

from pydantic import BaseModel, Field, JsonValue, model_validator

from app.schemas.documents import CloudProblem, StoredDocument
from app.schemas.problems import IR, QXProblem, Text
from app.schemas.quantum import Options
from app.schemas.routing import Candidate

Identifier = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_.-]{0,95}$")]
Kind = Literal[
    "optimization", "constraint_satisfaction", "scheduling", "graph", "search", "scientific"
]
Variable = Literal["binary", "integer", "continuous"]


class Limits(IR):
    max_variables: int | None = Field(default=None, gt=0)
    max_constraints: int | None = Field(default=None, ge=0)
    max_time_seconds: int | None = Field(default=None, gt=0)
    max_qubits: int | None = Field(default=None, gt=0)
    restrictions: tuple[Text, ...] = ()


class Backend(IR):
    id: Identifier
    kind: Literal["cpu", "gpu", "quantum_simulator", "qpu", "hybrid"]
    hardware: tuple[Text, ...] = Field(min_length=1)
    paid: bool


class Capabilities(IR):
    id: Identifier
    version: Text
    problem_types: tuple[Kind, ...] = Field(min_length=1)
    variable_types: tuple[Variable, ...]
    backend: Backend
    limits: Limits
    verification_requirements: tuple[Text, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def unique_declarations(self) -> Self:
        for values in (
            self.problem_types,
            self.variable_types,
            self.backend.hardware,
            self.verification_requirements,
        ):
            if len(set(values)) != len(values):
                raise ValueError("Duplicate capability declaration")
        return self


class CostEstimate(IR):
    amount: float = Field(ge=0)
    currency: str = Field(pattern="^[A-Z]{3}$")
    basis: Text


class QualityEstimate(IR):
    metric: Text
    value: float
    basis: Text


class Available(Capabilities):
    available: Literal[True]
    input_schema: dict[str, JsonValue]
    supports_cost_estimation: bool
    supports_quality_estimation: bool


UnavailableReason = Literal[
    "not_implemented", "disabled", "dependency_missing", "backend_unavailable"
]


class Unavailable(IR):
    id: Identifier
    available: Literal[False]
    reason: UnavailableReason


Entry = Annotated[Available | Unavailable, Field(discriminator="available")]


class Solver(ABC):
    """Adapters must honor the confirmed document's limits and compute permissions."""

    @property
    @abstractmethod
    def capabilities(self) -> Capabilities: ...

    @property
    @abstractmethod
    def input_model(self) -> type[QXProblem] | type[CloudProblem]: ...

    @abstractmethod
    def unavailable_reason(self) -> UnavailableReason | None:
        """Check local prerequisites only. Return None when usable."""

    @property
    def estimate_cost(self) -> Callable[[StoredDocument], CostEstimate | None] | None:
        return None

    @property
    def estimate_quality(self) -> Callable[[StoredDocument], QualityEstimate | None] | None:
        return None

    def assess(self, problem: StoredDocument, options: Options) -> Candidate | str:
        """Return a bounded offer or a reason to exclude. Never execute here."""
        return "No routing profile declared"

    def offer(self, problem: StoredDocument, cost: float, reason: str) -> Candidate:
        cap = self.capabilities
        limit = problem.policy.time_limit_seconds
        return Candidate(
            solver_id=cap.id,
            solver_version=cap.version,
            backend_id=cap.backend.id,
            cost_usd=cost,
            time_limit_seconds=min(limit, cap.limits.max_time_seconds or limit),
            rationale=reason,
        )

    @abstractmethod
    def solve(self, problem: StoredDocument) -> BaseModel:
        """Implementations supply their typed result. Discovery never invokes this."""
