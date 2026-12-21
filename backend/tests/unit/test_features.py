import json
from pathlib import Path
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.schemas.features import Features, Placement
from app.schemas.problems import QXProblem
from app.services.features import cloud_features, extract


def test_linear_features() -> None:
    data = json.loads(Path("examples/problem.json").read_text())
    data["variables"].extend(
        [{"name": name, "type": "binary", "lower": 0, "upper": 1} for name in ("x", "y")]
    )
    data["constraints"][0]["coefficients"]["x"] = -1
    problem = QXProblem(problem_id=uuid4(), **data)
    f = extract(problem)
    assert f == extract(problem) == Features.model_validate_json(f.model_dump_json())
    assert (f.variable_count, f.constraint_count, f.constraint_nonzeros) == (3, 1, 2)
    assert f.variable_types == {"binary": 2, "integer": 1}
    assert f.constraint_density == 2 / 3 and f.sparsity == 1 / 3
    assert f.interaction_groups == {"capacity": ["workers", "x"]}
    assert (f.objective_structure, f.objective_direction, f.objective_terms) == (
        "linear",
        "minimize",
        1,
    )
    assert f.estimated_formulation_units == 7
    assert f.graph_nodes is None and f.graph_edges is None


def test_graph() -> None:
    data = json.loads(Path("examples/problem.json").read_text())
    for key in ("variables", "constraints", "objective"):
        del data[key]
    data["problem"] = {
        "kind": "graph",
        "operation": "flow",
        "nodes": ["a", "b"],
        "directed": True,
        "edges": [{"source": "a", "target": "b"}],
    }
    f = extract(QXProblem(problem_id=uuid4(), **data))
    assert (f.graph_nodes, f.graph_edges) == (2, 1)
    assert f.constraint_density is None and f.sparsity is None
    assert f.objective_structure == "absent" and f.estimated_formulation_units == 3


def test_cloud() -> None:
    data = json.loads(Path("examples/placement.json").read_text())
    f = cloud_features(Placement.model_validate(data))
    assert (f.workload_count, f.resource_count) == (2, 2)
    assert (f.required_cpu_millicores, f.required_memory_mib) == (4000, 4096)
    assert f.cpu_utilization == 4 / 3 and f.memory_utilization == 0.5
    assert f.region_compatible_counts == {"api": 1, "db": 2}
    assert (f.affinity_count, f.anti_affinity_count) == (0, 1)
    data["workloads"][0]["allowed_regions"] = ["unknown"]
    assert cloud_features(Placement.model_validate(data)).region_compatible_counts["api"] == 0


@pytest.mark.parametrize("invalid", ["duplicate", "zero", "conflict", "unknown", "missing"])
def test_bad_inventory(invalid: str) -> None:
    data = json.loads(Path("examples/placement.json").read_text())
    if invalid == "duplicate":
        data["resources"] *= 2
    elif invalid == "zero":
        data["resources"][0]["memory_mib"] = 0
    elif invalid == "conflict":
        data["affinities"].append({"kind": "affinity", "left": "db", "right": "api"})
    elif invalid == "unknown":
        data["affinities"][0]["left"] = "unknown"
    else:
        del data["affinities"]
    with pytest.raises(ValidationError):
        Placement.model_validate(data)
