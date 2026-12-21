"""Synthetic labels exercise ranking behavior only. They are never published as evidence."""

import json
from pathlib import Path
from time import monotonic
from uuid import uuid4

import pytest

from app.config import BackendSettings
from app.routing.learning import MIN_GROUPS, pairs, rank, train, utility
from app.routing.rules import offers, vector
from app.schemas.documents import CloudProblem
from app.schemas.problems import QXProblem
from app.schemas.quantum import Options
from app.schemas.routing import Observation
from app.solvers.classical import CpSat, Enumeration
from app.solvers.quantum import TARGETS, QuantumSolver
from app.solvers.registry import SolverRegistry


def placement() -> CloudProblem:
    return CloudProblem(
        **json.loads(Path("examples/classical-feasible.json").read_text()), problem_id=uuid4()
    )


def test_fixed_compatibility() -> None:
    registry = SolverRegistry([Enumeration(), CpSat()])
    doc = placement()
    items, _ = offers(registry, doc, Options())
    assert [i.solver_id for i in items] == [CpSat.key, Enumeration.key]
    assert all(i.time_limit_seconds == 3 and i.prediction.quality is None for i in items)
    doc.placement.workloads.extend(doc.placement.workloads * 10)
    assert not offers(registry, doc, Options())[0]
    assert utility((1, 1, 1), 3, 0) > utility((1, 2, 1), 3, 0) > utility((1, 2, 1), 3, 1)


def test_paid_filters(backend_settings: BackendSettings) -> None:
    config = BackendSettings.model_validate(
        {
            **backend_settings.model_dump(),
            "braket_enabled": True,
            "braket_device_arn": "arn:aws:braket:us-west-2::device/qpu/example/test",
            "braket_bucket": "test",
            "braket_task_microusd": 1000,
            "braket_shot_microusd": 10,
            "braket_cap_microusd": 10000,
        }
    )
    registry = SolverRegistry([QuantumSolver(k, config) for k in TARGETS])
    doc = QXProblem(**json.loads(Path("examples/max-cut.json").read_text()), problem_id=uuid4())
    opts = Options(allow_paid=True, max_cost_usd=1.0)
    assert not offers(registry, doc, Options(qubits=4))[0]
    assert not offers(
        registry,
        doc.model_copy(update={"policy": doc.policy.model_copy(update={"allow_quantum": False})}),
        opts,
    )[0]
    assert len(offers(registry, doc, opts)[0]) == 1
    paid = doc.model_copy(
        update={"policy": doc.policy.model_copy(update={"allow_qpu": True, "budget": 1.0})}
    )
    assert len(offers(registry, paid, Options())[0]) == 1
    assert len(offers(registry, paid, Options(allow_paid=True, max_cost_usd=0.001))[0]) == 1
    items, rejected = offers(registry, paid, opts)
    assert [i.solver_id for i in items] == ["pennylane-qaoa", "braket"]
    assert "braket-mock" in rejected


def test_training_gate_and_rank() -> None:
    doc = placement()
    items, _ = offers(SolverRegistry([CpSat(), Enumeration()]), doc, Options())
    rows = []
    for i in range(MIN_GROUPS):
        batch = uuid4()
        for item in items:
            rows.append(
                Observation(
                    batch=batch,
                    group=str(i),
                    solver_id=item.solver_id,
                    solver_version=item.solver_version,
                    backend_id=item.backend_id,
                    features=vector(doc),
                    runtime_seconds=2.0 if item.solver_id == CpSat.key else 0.1,
                    status="OPTIMAL",
                    verified=True,
                    objective=4,
                    time_limit_seconds=3,
                    cost_usd=0.0,
                )
            )
    assert train(rows[:-1], monotonic() + 5) is None
    assert len(pairs(rows * 2)) == MIN_GROUPS
    with pytest.raises(TimeoutError):
        train(rows, 0)
    model = train(rows, monotonic() + 30)
    assert model and model.holdout_groups == 10 and model.training_groups == 40
    assert rank(model, items, [99999.0] * len(vector(doc))) is None
    assert rank(model, items[:1], vector(doc)) is None
    assert rank(model.model_copy(update={"model_score": 0.0}), items, vector(doc)) is None
    ranked = rank(model, items, vector(doc))
    assert ranked and ranked[0].solver_id == Enumeration.key
    assert ranked[0].prediction.uncertainty is not None
