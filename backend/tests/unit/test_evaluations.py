import json
from itertools import combinations, product
from pathlib import Path
from time import monotonic
from typing import Any
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.schemas.documents import CloudProblem, StoredDocument
from app.schemas.evaluations import Evaluation, EvaluationRequest, Submitted
from app.schemas.problems import Edge, Graph, QXProblem
from app.services.evaluations import SnapshotMismatch, compare, upper_bound
from app.solvers.classical import Unsupported

EAST = "host-east"
WEST = "host-west"
ASSIGN = {"api": EAST, "db": WEST, "cache": EAST}


def placement() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(Path("examples/classical-feasible.json").read_text())
    return {**data, "problem_id": uuid4()}


def evaluate(doc: StoredDocument, *items: Submitted) -> Evaluation:
    body = EvaluationRequest(problem_id=doc.problem_id, candidates=list(items))
    return compare(doc, body, {}, monotonic() + 2)


def test_cost_and_claims() -> None:
    doc = CloudProblem.model_validate(placement())
    report = evaluate(
        doc,
        Submitted(assignment=ASSIGN, status="OPTIMAL", objective=-1),
        Submitted(assignment=ASSIGN),
        Submitted(assignment=ASSIGN, objective=4),
    )
    liar, first, second = report.candidates
    assert liar.feasible and not liar.accepted and not liar.best_found and not liar.proven_optimal
    assert liar.recomputed_objective == 4 and liar.violations == ["objective_mismatch"]
    assert report.best_objective == report.objective_bound == 4
    assert first.best_found and second.best_found and first.proven_optimal and second.proven_optimal
    assert Evaluation.model_validate_json(report.model_dump_json()) == report


@pytest.mark.parametrize(
    ("change", "violation"),
    [
        ({"api": "unknown"}, "unknown_resource"),
        ({"typo": WEST}, "assignment_keys"),
        ({"cache": WEST}, "region"),
        ({"cache": WEST}, "affinity"),
        ({"db": EAST}, "anti_affinity"),
        ({"db": EAST}, "cpu"),
        ({"db": EAST}, "memory"),
        ({"api": WEST}, "linear_constraint"),
    ],
)
def test_infeasible(change: dict[str, str], violation: str) -> None:
    report = evaluate(
        CloudProblem.model_validate(placement()),
        Submitted(assignment={**ASSIGN, **change}, status="OPTIMAL"),
    )
    result = report.candidates[0]
    assert violation in result.violations and not result.feasible
    assert not result.accepted and not result.best_found and not result.proven_optimal
    assert report.best_objective is None


def test_best_is_not_proof() -> None:
    data = placement()
    data["placement"]["affinities"] = []
    data["constraints"] = []
    data["objective"]["coefficients"]["x_1_0"] = 1
    data["objective"]["coefficients"]["x_1_1"] = 2
    doc = CloudProblem.model_validate(data)
    report = evaluate(
        doc,
        Submitted(assignment=ASSIGN, status="OPTIMAL"),
        Submitted(assignment={**ASSIGN, "api": WEST, "db": EAST}),
    )
    assert report.direction == "minimize" and report.objective_bound == 4
    assert report.best_objective == 5
    first, second = report.candidates
    assert first.best_found and not first.proven_optimal
    assert second.feasible and not second.best_found


def test_cut() -> None:
    doc = QXProblem(**json.loads(Path("examples/max-cut.json").read_text()), problem_id=uuid4())
    cut = {"a": "0", "b": "1", "c": "0"}
    report = evaluate(
        doc,
        Submitted(assignment=cut),
        Submitted(assignment={**cut, "c": "1"}, status="OPTIMAL"),
        Submitted(assignment={**cut, "a": "2"}),
        Submitted(assignment={}),
        Submitted(assignment=cut, objective=6),
    )
    good, lower, bad, empty, lie = report.candidates
    assert report.direction == "maximize" and report.best_objective == report.objective_bound == 5
    assert good.proven_optimal and good.best_found
    assert lower.feasible and lower.recomputed_objective == 4 and not lower.proven_optimal
    assert bad.violations == ["nonbinary"] and empty.violations == ["assignment_keys"]
    assert not lie.accepted and lie.recomputed_objective == 5


def test_bound_with_overlapping_triangles() -> None:
    nodes = list("abcde")
    edges = [
        Edge(source=a, target=b, weight=i + 1) for i, (a, b) in enumerate(combinations(nodes, 2))
    ]
    graph = Graph(kind="graph", operation="max_cut", directed=False, nodes=nodes, edges=edges)
    bound = upper_bound(graph)
    for values in product("01", repeat=len(nodes)):
        side = dict(zip(nodes, values, strict=True))
        assert sum(e.weight for e in edges if side[e.source] != side[e.target]) <= bound


def test_reject_invalid_envelopes() -> None:
    items: list[dict[str, Any]]
    for items in (
        [],
        [{"assignment": {}, "objective": True}],
        [{"assignment": {}, "verified": True}],
        [{"assignment": {}, "execution_id": uuid4()}],
        [{"assignment": {"a": 1}}],
        [{"assignment": {}}] * 33,
    ):
        with pytest.raises(ValidationError):
            EvaluationRequest.model_validate({"problem_id": uuid4(), "candidates": items})


def test_deadline_and_profile() -> None:
    doc = CloudProblem.model_validate(placement())
    body = EvaluationRequest(problem_id=doc.problem_id, candidates=[Submitted(assignment=ASSIGN)])
    with pytest.raises(TimeoutError):
        compare(doc, body, {}, 0)
    with pytest.raises(SnapshotMismatch):
        compare(doc, body.model_copy(update={"problem_id": uuid4()}), {}, monotonic() + 1)
    with pytest.raises(Unsupported):
        evaluate(doc.model_copy(update={"objective": None}), Submitted(assignment=ASSIGN))
