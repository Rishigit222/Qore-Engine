"""Provider-neutral compiler contracts."""

from typing import Literal, Protocol

from pydantic import Field

from app.schemas.problems import IR, ComputePolicy, ProblemCreate, Text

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


class RequestText(IR):
    text: Text
    policy: ComputePolicy | None = None


class Clarification(RequestText):
    answers: list[Text] = Field(min_length=1, max_length=10)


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
    problem: ProblemCreate | None = None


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
