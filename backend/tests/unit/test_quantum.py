import json
from io import BytesIO
from pathlib import Path
from time import monotonic
from unittest.mock import Mock
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.config import BackendSettings
from app.quantum import braket, circuit
from app.quantum.maxcut import InvalidGraph, baseline, build_qubo, cut, energy, graph_for
from app.schemas.problems import QXProblem
from app.schemas.quantum import Options
from app.solvers.quantum import QuantumSolver
from app.solvers.registry import SolverUnavailable


@pytest.fixture
def doc() -> QXProblem:
    return QXProblem(**json.loads(Path("examples/max-cut.json").read_text()), problem_id=uuid4())


def test_energy(doc: QXProblem) -> None:
    graph = graph_for(doc, 3)
    q = build_qubo(graph)
    for i in range(8):
        bits = format(i, "03b")
        assert energy(q, bits) == -cut(graph, bits)
    assert baseline(graph, monotonic() + 1).optimum == 5
    with pytest.raises(TimeoutError):
        baseline(graph, 0)
    with pytest.raises(InvalidGraph):
        graph_for(doc, 2)
    graph.edges.append(graph.edges[0])
    with pytest.raises(InvalidGraph):
        graph_for(doc, None)


@pytest.mark.parametrize("field", ["qubits", "shots", "depth", "evaluations", "max_cost_usd"])
def test_limits(field: str) -> None:
    with pytest.raises(ValidationError):
        Options.model_validate({field: 0})


def test_sampling(
    doc: QXProblem, backend_settings: BackendSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    solver = QuantumSolver("pennylane-qaoa", backend_settings)
    opts = Options(optimizer="random_search", depth=2, evaluations=3, seed=9, shots=128)
    run = solver.solve(doc, options=opts)
    assert run.verified and run.result.objective == 5
    assert run.result == solver.solve(doc, options=opts).result
    monkeypatch.setattr(circuit, "local_samples", Mock(return_value=["000"] * opts.shots))
    assert solver.solve(doc, options=opts).result.status == "UNKNOWN"
    monkeypatch.setattr(circuit, "local_samples", Mock(return_value=["002"] * opts.shots))
    assert solver.solve(doc, options=opts).result.status == "ERROR"
    monkeypatch.setattr(circuit, "optimize", Mock(side_effect=TimeoutError))
    assert solver.solve(doc).result.status == "TIMEOUT"
    with pytest.raises(PermissionError):
        solver.solve(
            doc.model_copy(
                update={"policy": doc.policy.model_copy(update={"allow_quantum": False})}
            )
        )


def test_paid(
    doc: QXProblem, backend_settings: BackendSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    with pytest.raises(SolverUnavailable):
        QuantumSolver("braket", backend_settings).solve(doc)
    arn = "arn:aws:braket:us-west-2::device/qpu/example/test"
    config = BackendSettings.model_validate(
        {
            **backend_settings.model_dump(),
            "braket_enabled": True,
            "braket_device_arn": arn,
            "braket_bucket": "example",
            "braket_task_microusd": 100000,
            "braket_shot_microusd": 1000,
            "braket_cap_microusd": 102000,
        }
    )
    solver = QuantumSolver("braket", config)
    api = Mock()
    factory = Mock(return_value=api)
    monkeypatch.setattr(braket, "client", factory)
    paid = doc.model_copy(
        update={"policy": doc.policy.model_copy(update={"allow_qpu": True, "budget": 1.0})}
    )
    opts = Options(shots=2, evaluations=1, allow_paid=True, max_cost_usd=0.102)
    with pytest.raises(PermissionError):
        solver.solve(doc, options=opts)
    for change in (
        {"shots": 3, "max_cost_usd": 1.0},
        {"max_cost_usd": 0.1},
        {"allow_paid": False},
        {"max_cost_usd": None},
    ):
        with pytest.raises(PermissionError):
            solver.solve(paid, options=opts.model_copy(update=change))
    factory.assert_not_called()
    api.get_device.return_value = {"deviceType": "QPU", "deviceStatus": "ONLINE"}
    api.create_quantum_task.return_value = {"quantumTaskArn": "test"}
    api.get_quantum_task.return_value = {"status": "COMPLETED", "outputS3Directory": "example"}
    data = {
        "taskMetadata": {"id": "test", "deviceId": arn},
        "measuredQubits": [0, 1, 2],
        "measurements": [[0, 1, 0], [0, 0, 0]],
    }
    api.get_object.return_value = {"Body": BytesIO(json.dumps(data).encode())}
    run = solver.solve(paid, options=opts)
    assert run.verified and run.result.objective == 5 and run.quantum.task_arn == "test"
    assert run.quantum.estimated_cost_usd == 0.102
    api.create_quantum_task.assert_called_once()
    assert "OPENQASM" in api.create_quantum_task.call_args.kwargs["action"]
    api.get_device.return_value = {"deviceType": "SIMULATOR"}
    assert solver.solve(paid, options=opts).result.status == "ERROR"
    api.create_quantum_task.assert_called_once()
