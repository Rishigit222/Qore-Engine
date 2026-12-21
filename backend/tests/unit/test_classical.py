import json
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.schemas.documents import CloudProblem
from app.schemas.executions import Outcome
from app.services.placement_check import verify
from app.solvers.classical import CpSat, Enumeration, PlacementSolver, Unsupported


def sample(kind: str = "feasible") -> dict[str, Any]:
    doc: dict[str, Any] = json.loads(Path(f"examples/classical-{kind}.json").read_text())
    return {**doc, "problem_id": uuid4()}


@pytest.mark.parametrize("solver", [CpSat(), Enumeration()])
def test_exact(solver: PlacementSolver) -> None:
    doc = CloudProblem.model_validate(sample())
    result = solver.solve(doc)
    assert result.status == "OPTIMAL" and result.objective == 4
    assert result.assignment == {"api": "host-east", "db": "host-west", "cache": "host-east"}
    assert verify(doc, result)
    assert solver.search(doc, 0).status == "TIMEOUT"
    assert solver.solve(CloudProblem.model_validate(sample("infeasible"))).status == "INFEASIBLE"


@pytest.mark.parametrize("case", ["memory", "region", "affinity", "anti", "upper", "lower"])
def test_hard_constraints(case: str) -> None:
    data = sample()
    placement = data["placement"]
    if case == "memory":
        placement["resources"][0]["memory_mib"] = 512
    elif case == "region":
        placement["workloads"][0]["allowed_regions"] = ["west"]
    elif case == "affinity":
        placement["affinities"][0]["kind"] = "anti_affinity"
    elif case == "anti":
        placement["affinities"][1]["kind"] = "affinity"
        placement["resources"][0].update(cpu_millicores=2000, memory_mib=2048)
    else:
        data["constraints"].append(
            {
                "name": "limit",
                "coefficients": {"x_1_1": 1},
                "operator": "<=" if case == "upper" else ">=",
                "rhs": 0 if case == "upper" else 2,
            }
        )
    doc = CloudProblem.model_validate(data)
    for solver in (CpSat(), Enumeration()):
        result = solver.solve(doc)
        if case == "anti":
            assert result.objective == 6 and verify(doc, result)
        else:
            assert result.status == "INFEASIBLE" and result.assignment is None


@pytest.mark.parametrize(
    "case", ["unknown", "wrong_cost", "cpu", "region", "missing", "pin", "affinity"]
)
def test_verifier(case: str) -> None:
    data = sample()
    assigned = {"api": "host-east", "db": "host-west", "cache": "host-east"}
    if case == "missing":
        del assigned["db"]
    elif case == "unknown":
        assigned["db"] = "absent"
    elif case == "cpu":
        data["placement"]["resources"][0]["cpu_millicores"] = 500
    elif case == "region":
        data["placement"]["workloads"][0]["allowed_regions"] = ["west"]
    elif case == "affinity":
        data["placement"]["affinities"][0]["kind"] = "anti_affinity"
    elif case == "pin":
        data["constraints"][0]["rhs"] = 0
    result = Outcome(
        status="FEASIBLE", assignment=assigned, objective=0 if case == "wrong_cost" else 4
    )
    assert not verify(CloudProblem.model_validate(data), result)


@pytest.mark.parametrize("case", ["price", "missing", "fraction", "maximize", "integer"])
def test_reject_unsupported(case: str) -> None:
    doc = sample()
    if case == "price":
        doc["objective"]["coefficients"]["x_0_0"] = -1
    elif case == "missing":
        del doc["objective"]["coefficients"]["x_0_0"]
    elif case == "fraction":
        doc["constraints"][0]["rhs"] = 0.5
    elif case == "maximize":
        doc["objective"]["direction"] = "maximize"
    else:
        doc["variables"][0]["type"] = "integer"
    with pytest.raises(Unsupported):
        CpSat().solve(CloudProblem.model_validate(doc))


def test_outcome_invariant() -> None:
    with pytest.raises(ValidationError):
        Outcome(status="OPTIMAL")
    with pytest.raises(ValidationError):
        Outcome(status="UNKNOWN", objective=2)


def test_enumeration_cap() -> None:
    data = sample()
    jobs = data["placement"]["workloads"]
    for i in range(3, 17):
        jobs.append({**jobs[0], "name": f"job_{i}"})
        for j in range(2):
            key = f"x_{i}_{j}"
            data["variables"].append({**data["variables"][0], "name": key})
            data["objective"]["coefficients"][key] = 1
    with pytest.raises(Unsupported):
        Enumeration().solve(CloudProblem.model_validate(data))


def test_enumeration_returns_incumbent_on_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.solvers import classical

    ticks = iter([0.0, 0.0, 0.0, 2.0])
    monkeypatch.setattr(classical, "monotonic", lambda: next(ticks))
    doc = CloudProblem.model_validate(sample())
    result = Enumeration().search(doc, 1.0)
    assert result.status == "FEASIBLE" and result.reason == "time_limit" and verify(doc, result)


def test_deterministic_comparison() -> None:
    for seed in range(12):
        data = sample()
        data["constraints"] = []
        placement = data["placement"]
        placement["affinities"] = []
        placement["resources"][0]["memory_mib"] = 512 if seed % 2 else 1024
        prices = data["objective"]["coefficients"]
        for i, key in enumerate(prices):
            prices[key] = 1 + (seed * 7 + i * 11) % 13
        doc = CloudProblem.model_validate(data)
        first, second = CpSat().solve(doc), Enumeration().solve(doc)
        assert first.status == second.status == "OPTIMAL"
        assert first.objective == second.objective and verify(doc, first) and verify(doc, second)
