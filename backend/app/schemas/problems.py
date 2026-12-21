"""QX-IR 1.0.0. Pure data contracts with no execution dependencies."""

from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Name = Annotated[str, StringConstraints(pattern=r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")]
Text = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=1024, pattern=r"^[^\x00]+$"),
]
Number = int | float


class IR(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", allow_inf_nan=False, frozen=True)


class DecisionVariable(IR):
    name: Name
    type: Literal["binary", "integer", "continuous"]
    lower: Number
    upper: Number

    @model_validator(mode="after")
    def domain(self) -> Self:
        if self.lower > self.upper:
            raise ValueError("Reversed bounds")
        if self.type != "continuous" and not (
            isinstance(self.lower, int) and isinstance(self.upper, int)
        ):
            raise ValueError("Discrete bounds must be integers")
        if self.type == "binary" and (self.lower, self.upper) != (0, 1):
            raise ValueError("Binary domain must be [0,1]")
        return self


class Linear(IR):
    coefficients: dict[Name, Number] = Field(min_length=1)

    @model_validator(mode="after")
    def nonzero(self) -> Self:
        if 0 in self.coefficients.values():
            raise ValueError("Omit zero coefficients")
        return self


class ProblemObjective(Linear):
    direction: Literal["minimize", "maximize"]


class ProblemConstraint(Linear):
    name: Name
    operator: Literal["<=", "==", ">="]
    rhs: Number


class ProblemData(IR):
    name: Name
    reference: Text
    format: Text
    sha256: Annotated[str, Field(pattern="^[a-f0-9]{64}$")] | None = None


class ComputePolicy(IR):
    time_limit_seconds: int = Field(gt=0)
    budget: float = Field(ge=0)
    currency: str = Field(pattern="^[A-Z]{3}$")
    max_relative_gap: float = Field(default=0, ge=0, le=1)
    require_feasible: bool = True
    allow_quantum: bool = False
    allow_qpu: bool = False

    @model_validator(mode="after")
    def permissions(self) -> Self:
        if self.allow_qpu and not self.allow_quantum:
            raise ValueError("Hardware requires quantum permission")
        return self


class ProblemMetadata(IR):
    title: Text
    description: Text | None = None
    seed: int | None = Field(default=None, ge=0)


class Task(IR):
    name: Name
    duration: int = Field(gt=0)
    resource: Name
    after: list[Name] = Field(default_factory=list)


class Edge(IR):
    source: Name
    target: Name
    weight: Number = 1


class Optimization(IR):
    kind: Literal["optimization"]


class Satisfaction(IR):
    kind: Literal["constraint_satisfaction"]


class Schedule(IR):
    kind: Literal["scheduling"]
    time_unit: Text
    tasks: list[Task] = Field(min_length=1)

    @model_validator(mode="after")
    def precedences(self) -> Self:
        from graphlib import TopologicalSorter

        graph = {task.name: task.after for task in self.tasks}
        if len(graph) != len(self.tasks) or any(set(a) - graph.keys() for a in graph.values()):
            raise ValueError("Duplicate task or missing predecessor")
        tuple(TopologicalSorter(graph).static_order())
        return self


class Graph(IR):
    kind: Literal["graph"]
    operation: Name
    directed: bool
    nodes: list[Name] = Field(min_length=1)
    edges: list[Edge]

    @model_validator(mode="after")
    def endpoints(self) -> Self:
        nodes = set(self.nodes)
        if len(nodes) != len(self.nodes) or any({e.source, e.target} - nodes for e in self.edges):
            raise ValueError("Duplicate node or unknown endpoint")
        return self


class Search(IR):
    kind: Literal["search"]
    initial_state: Text
    goal: Text
    transitions_data: Name


class Scientific(IR):
    kind: Literal["scientific"]
    discipline: Text
    method: Text
    units: dict[Name, Text]
    tolerance: float = Field(gt=0)


class ProblemFields(IR):
    problem: Optimization | Satisfaction | Schedule | Graph | Search | Scientific = Field(
        discriminator="kind"
    )
    metadata: ProblemMetadata
    policy: ComputePolicy
    variables: list[DecisionVariable] = Field(default_factory=list)
    objective: ProblemObjective | None = None
    constraints: list[ProblemConstraint] = Field(default_factory=list)
    data: list[ProblemData] = Field(default_factory=list)

    @model_validator(mode="after")
    def consistency(self) -> Self:
        names = {v.name for v in self.variables}
        inputs = {d.name for d in self.data}
        if (
            len(names) != len(self.variables)
            or len(inputs) != len(self.data)
            or len({c.name for c in self.constraints}) != len(self.constraints)
        ):
            raise ValueError("Duplicate names")
        expressions: list[Linear] = list(self.constraints)
        if self.objective:
            expressions.append(self.objective)
        if any(set(expr.coefficients) - names for expr in expressions):
            raise ValueError("Unknown decision variable")
        if isinstance(self.problem, Optimization) and self.objective is None:
            raise ValueError("Optimization requires an objective")
        if isinstance(self.problem, Satisfaction) and (self.objective or not self.constraints):
            raise ValueError("Satisfaction requires constraints and no objective")
        if isinstance(self.problem, Search) and self.problem.transitions_data not in inputs:
            raise ValueError("Missing transition data")
        return self


class ProblemCreate(ProblemFields):
    schema_version: Literal["1.0.0"]


class QXProblem(ProblemCreate):
    problem_id: UUID
