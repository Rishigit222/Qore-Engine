import json
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.schemas.problems import ProblemCreate, QXProblem


def example() -> dict[str, Any]:
    result: dict[str, Any] = json.loads(Path("examples/problem.json").read_text())
    return result


@pytest.mark.parametrize(
    "kind",
    ["optimization", "constraint_satisfaction", "scheduling", "graph", "search", "scientific"],
)
def test_families(kind: str) -> None:
    doc = example()
    variants: dict[str, dict[str, object]] = {
        "scheduling": {
            "time_unit": "hour",
            "tasks": [{"name": "a", "duration": 2, "resource": "cpu"}],
        },
        "graph": {
            "nodes": ["a", "b"],
            "operation": "connectivity",
            "directed": False,
            "edges": [{"source": "a", "target": "b"}],
        },
        "search": {"initial_state": "a", "goal": "b", "transitions_data": "steps"},
        "scientific": {
            "discipline": "physics",
            "method": "integration",
            "units": {"t": "s"},
            "tolerance": 0.01,
        },
    }
    doc["problem"] = {"kind": kind, **variants.get(kind, {})}
    doc["data"] = [{"name": "steps", "reference": "dataset:steps-v1", "format": "json"}]
    if kind != "optimization":
        doc.pop("objective")
    value = QXProblem.model_validate({**doc, "problem_id": uuid4()})
    assert QXProblem.model_validate_json(value.model_dump_json()) == value


@pytest.mark.parametrize(
    ("path", "value"),
    [
        ("schema_version", "2"),
        ("objective", None),
        ("objective.direction", "solve"),
        ("objective.coefficients", {"missing": 2}),
        ("objective.coefficients", {"workers": 0}),
        ("policy.budget", -1),
        ("policy.budget", float("inf")),
        ("policy.time_limit_seconds", True),
        ("policy.max_relative_gap", 1.2),
        ("policy.allow_qpu", True),
        ("policy.allow_quantum", "true"),
        ("problem_id", "forged"),
        ("provider", "vendor"),
        ("problem.kind", "constraint_satisfaction"),
        (
            "problem",
            {
                "kind": "graph",
                "operation": "path",
                "directed": True,
                "nodes": ["a"],
                "edges": [{"source": "a", "target": "b"}],
            },
        ),
        (
            "problem",
            {"kind": "search", "initial_state": "a", "goal": "b", "transitions_data": "unknown"},
        ),
        (
            "problem",
            {
                "kind": "scheduling",
                "time_unit": "s",
                "tasks": [{"name": "a", "duration": 1, "resource": "cpu", "after": ["a"]}],
            },
        ),
        ("metadata.title", "  "),
    ],
)
def test_reject(path: str, value: object) -> None:
    doc = example()
    target = doc
    *parts, key = path.split(".")
    for part in parts:
        target = target[part]
    target[key] = value
    with pytest.raises(ValidationError):
        ProblemCreate.model_validate(doc)


@pytest.mark.parametrize(
    ("domain", "valid"), [("binary", False), ("integer", False), ("continuous", True)]
)
def test_bounds(domain: str, valid: bool) -> None:
    doc = example()
    var = doc["variables"][0]
    var.update(type=domain, lower=0.5)
    if valid:
        ProblemCreate.model_validate(doc)
    else:
        with pytest.raises(ValidationError):
            ProblemCreate.model_validate(doc)
    var.update(lower=20)
    with pytest.raises(ValidationError):
        ProblemCreate.model_validate(doc)
    var.update(lower=0, upper=1)
    ProblemCreate.model_validate(doc)
    doc["variables"].append(var)
    with pytest.raises(ValidationError):
        ProblemCreate.model_validate(doc)
