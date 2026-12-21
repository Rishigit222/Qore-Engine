from collections.abc import Callable
from typing import cast

import pytest
from pydantic import BaseModel, ValidationError

from app.schemas.documents import CloudProblem, StoredDocument
from app.solvers.contracts import (
    Available,
    Backend,
    Capabilities,
    CostEstimate,
    Limits,
    QualityEstimate,
    Solver,
    UnavailableReason,
)
from app.solvers.registry import SolverRegistry, SolverUnavailable


class Probe(Solver):
    """Test-only adapter. Discovery must never compute a result."""

    def __init__(self, key: str) -> None:
        self.key = key
        self.reason: UnavailableReason | None = None

    @property
    def capabilities(self) -> Capabilities:
        return Capabilities(
            id=self.key,
            version="test-1",
            problem_types=("optimization",),
            variable_types=("integer", "binary"),
            backend=Backend(id="test.cpu", kind="cpu", hardware=("CPU",), paid=False),
            limits=Limits(max_time_seconds=5, max_variables=12),
            verification_requirements=("bounds", "constraints", "objective"),
        )

    @property
    def input_model(self) -> type[CloudProblem]:
        return CloudProblem

    def unavailable_reason(self) -> UnavailableReason | None:
        return self.reason

    def solve(self, problem: StoredDocument) -> BaseModel:
        raise AssertionError("Discovery attempted execution")


class EstimatingProbe(Probe):
    @property
    def estimate_cost(self) -> Callable[[StoredDocument], CostEstimate | None]:
        return self.cost

    @property
    def estimate_quality(self) -> Callable[[StoredDocument], QualityEstimate | None]:
        return self.quality

    def cost(self, problem: StoredDocument) -> CostEstimate | None:
        raise AssertionError("Discovery invoked the cost estimator")

    def quality(self, problem: StoredDocument) -> QualityEstimate | None:
        raise AssertionError("Discovery invoked the quality estimator")


def test_default_catalog() -> None:
    registry = SolverRegistry()
    rows = registry.catalog()
    assert [r.id for r in rows] == ["braket", "ortools-cp-sat", "pennylane-qaoa"]
    for row in rows:
        assert not row.available and row.reason == "not_implemented"
        with pytest.raises(SolverUnavailable):
            registry.resolve(row.id)
    with pytest.raises(SolverUnavailable):
        registry.resolve("unknown")


def test_metadata_and_extension() -> None:
    plain = Probe("z")
    estimates = EstimatingProbe("a")
    registry = SolverRegistry([plain, estimates], planned=["a"])
    assert registry.resolve("a") is estimates
    first, second = registry.catalog()
    assert isinstance(first, Available) and isinstance(second, Available)
    assert first.id == "a" and second.id == "z"
    assert first.supports_cost_estimation and first.supports_quality_estimation
    assert not second.supports_cost_estimation and not second.supports_quality_estimation
    assert first.input_schema == CloudProblem.model_json_schema()
    assert first.backend.kind == "cpu" and first.limits.max_variables == 12
    first.input_schema.clear()
    assert registry.catalog()[0] != first


@pytest.mark.parametrize("reason", ["disabled", "dependency_missing", "backend_unavailable"])
def test_recheck_availability(reason: UnavailableReason) -> None:
    probe = Probe("probe")
    registry = SolverRegistry([probe], planned=[])
    assert registry.resolve("probe") is probe
    probe.reason = reason
    item = registry.catalog()[0]
    assert not item.available and item.reason == reason
    with pytest.raises(SolverUnavailable):
        registry.resolve("probe")
    probe.reason = None
    assert registry.resolve("probe") is probe


def test_reject_invalid_registration() -> None:
    with pytest.raises(TypeError):
        SolverRegistry([cast(Solver, object())])
    with pytest.raises(ValueError, match="Duplicate"):
        SolverRegistry([Probe("same"), Probe("same")])
    probe = Probe("original")
    registry = SolverRegistry([probe])
    probe.key = "changed"
    with pytest.raises(ValueError, match="changed"):
        registry.catalog()


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("id", "bad name"),
        ("version", " "),
        ("problem_types", ()),
        ("variable_types", ("integer", "integer")),
        ("verification_requirements", ()),
        ("variable_types", ("text",)),
    ],
)
def test_capability_validation(field: str, value: object) -> None:
    payload = Probe("probe").capabilities.model_dump()
    with pytest.raises(ValidationError):
        Capabilities.model_validate({**payload, field: value})


def test_estimate_validation() -> None:
    with pytest.raises(ValidationError):
        CostEstimate(amount=-1, currency="USD", basis="test")
    with pytest.raises(ValidationError):
        QualityEstimate(metric="gap", value=float("nan"), basis="test")
    with pytest.raises(ValidationError):
        Limits(max_qubits=0)
