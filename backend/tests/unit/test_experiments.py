from unittest.mock import Mock
from uuid import uuid4

import pytest

from app.repositories.jobs import Conflict, NotFound
from app.schemas.executions import ComputeRequest
from app.schemas.quantum import Options, QuantumRequest
from app.schemas.routing import Candidate, Decision
from app.services.experiments import require_decision


def test_explicit_link_validation() -> None:
    memory = Mock()
    pid = uuid4()
    key = uuid4()
    require_decision(memory, ComputeRequest(problem_id=pid), "digest")
    memory.decision.assert_not_called()
    request = ComputeRequest(problem_id=pid, decision_id=key)
    memory.decision.return_value = None
    with pytest.raises(NotFound):
        require_decision(memory, request, "digest")
    decision = Decision(
        decision_id=key,
        problem_id=pid,
        problem_digest="digest",
        strategy="rule_based",
        model_version=None,
        selected=None,
        alternatives=[],
        excluded={},
        explanation="No match",
        quantum_suitable=False,
    )
    memory.decision.return_value = (decision, Options())
    with pytest.raises(Conflict):
        require_decision(memory, request, "digest")
    pick = Candidate(
        solver_id="pennylane-qaoa",
        solver_version="1",
        backend_id="local",
        cost_usd=0.0,
        time_limit_seconds=5,
        rationale="test",
    )
    memory.decision.return_value = (
        decision.model_copy(update={"selected": pick}),
        Options(seed=42),
    )
    with pytest.raises(Conflict):
        require_decision(memory, request, "digest")
    graph = QuantumRequest(problem_id=pid, decision_id=key, options=Options(seed=42))
    with pytest.raises(Conflict):
        require_decision(memory, graph, "stale")
    with pytest.raises(Conflict):
        require_decision(memory, graph.model_copy(update={"options": Options(seed=41)}), "digest")
    require_decision(memory, graph, "digest")
