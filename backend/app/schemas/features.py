"""Feature schema v1 and explicit, provider-independent placement inputs."""

from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import Field, model_validator

from app.schemas.problems import IR, Text

Quantity = Annotated[int, Field(gt=0, le=10**12)]


class Capacity(IR):
    name: Text
    cpu_millicores: Quantity
    memory_mib: Quantity


class Workload(Capacity):
    allowed_regions: list[Text] = Field(min_length=1, max_length=100)


class Resource(Capacity):
    region: Text


class Affinity(IR):
    kind: Literal["affinity", "anti_affinity"]
    left: Text
    right: Text


class Placement(IR):
    workloads: list[Workload] = Field(min_length=1, max_length=1000)
    resources: list[Resource] = Field(min_length=1, max_length=1000)
    affinities: list[Affinity] = Field(max_length=5000)

    @model_validator(mode="after")
    def consistent(self) -> Self:
        names = {w.name for w in self.workloads}
        if len(names) != len(self.workloads) or len({r.name for r in self.resources}) != len(
            self.resources
        ):
            raise ValueError("Duplicate workload or resource")
        pairs = set()
        for rule in self.affinities:
            pair = frozenset((rule.left, rule.right))
            if len(pair) != 2 or not pair <= names or pair in pairs:
                raise ValueError("Invalid or repeated workload pair")
            pairs.add(pair)
        return self


class CloudFeatures(IR):
    workload_count: int
    resource_count: int
    required_cpu_millicores: int
    required_memory_mib: int
    available_cpu_millicores: int
    available_memory_mib: int
    cpu_utilization: float
    memory_utilization: float
    region_compatible_counts: dict[str, int]
    region_compatibility: float
    affinity_count: int
    anti_affinity_count: int


class Features(IR):
    schema_version: Literal["1.0.0"] = "1.0.0"
    problem_id: UUID
    input_digest: str
    variable_count: int
    constraint_count: int
    variable_types: dict[str, int]
    constraint_nonzeros: int
    constraint_density: float | None
    sparsity: float | None
    objective_structure: Literal["linear", "absent"]
    objective_direction: Literal["minimize", "maximize"] | None
    objective_terms: int
    graph_nodes: int | None
    graph_edges: int | None
    interaction_groups: dict[str, list[str]]
    estimated_formulation_units: int
    cloud: CloudFeatures | None
