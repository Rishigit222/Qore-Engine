"""Score original input data, never solver transformations or claimed optima."""

from itertools import combinations
from time import monotonic
from uuid import UUID

from app.compiler.confirmation import fingerprint, require_confirmed
from app.quantum.maxcut import graph_for
from app.repositories.executions import Executions
from app.repositories.problems import Problems
from app.schemas.documents import CloudProblem, StoredDocument
from app.schemas.evaluations import (
    Assessment,
    Evaluation,
    EvaluationRequest,
    Reference,
    Submitted,
    Violation,
)
from app.schemas.executions import Execution, Outcome
from app.schemas.problems import Graph
from app.services.placement_check import check_placement
from app.services.problems import MissingProblem, ProblemService
from app.solvers.classical import Unsupported, check_profile


class SnapshotMismatch(Exception):
    """An execution refers to another input or version."""


def lower_bound(doc: CloudProblem) -> int:
    # Drop coupling constraints. Every workload still needs one host.
    if doc.objective is None:
        raise Unsupported
    prices = doc.objective.coefficients
    return sum(
        min(int(prices[f"x_{i}_{j}"]) for j in range(len(doc.placement.resources)))
        for i in range(len(doc.placement.workloads))
    )


def upper_bound(graph: Graph) -> int:
    # At least one edge of every triangle stays uncut. Removing used edges
    # prevents double-counting a loss when triangles overlap.
    edges = {frozenset((e.source, e.target)): int(e.weight) for e in graph.edges}
    total = sum(edges.values())
    for nodes in combinations(sorted(graph.nodes), 3):
        triangle = {frozenset(pair) for pair in combinations(nodes, 2)}
        if triangle <= edges.keys():
            total -= min(edges[k] for k in triangle)
            for k in triangle:
                del edges[k]
    return total


def check_cut(graph: Graph, assignment: dict[str, str]) -> tuple[int | None, list[Violation]]:
    if set(assignment) != set(graph.nodes):
        return None, ["assignment_keys"]
    if set(assignment.values()) - {"0", "1"}:
        return None, ["nonbinary"]
    return sum(
        int(e.weight) for e in graph.edges if assignment[e.source] != assignment[e.target]
    ), []


def compare(
    doc: StoredDocument, body: EvaluationRequest, runs: dict[UUID, Execution], deadline: float
) -> Evaluation:
    digest = fingerprint(doc)
    if doc.problem_id != body.problem_id:
        raise SnapshotMismatch
    graph = None
    if isinstance(doc, CloudProblem):
        bound = lower_bound(check_profile(doc))
    else:
        graph = graph_for(doc, None)
        bound = upper_bound(graph)
    results = []
    for index, item in enumerate(body.candidates):
        if monotonic() >= deadline:
            raise TimeoutError
        key = None
        candidate: Submitted | Outcome
        if isinstance(item, Reference):
            key = item.execution_id
            run = runs.get(key)
            if run is None:
                raise MissingProblem
            if (
                run.execution_id != key
                or run.problem_id != doc.problem_id
                or run.problem_digest != digest
            ):
                raise SnapshotMismatch
            candidate = run.result
        else:
            candidate = item
        assignment = candidate.assignment
        violations: list[Violation]
        if assignment is None:
            value, violations = None, ["no_assignment"]
        elif isinstance(doc, CloudProblem):
            value, violations = check_placement(doc, assignment)
        elif graph is not None:
            value, violations = check_cut(graph, assignment)
        else:
            raise Unsupported
        feasible = not violations
        if value is not None and candidate.objective is not None and value != candidate.objective:
            violations.append("objective_mismatch")
        results.append(
            Assessment(
                index=index,
                execution_id=key,
                claimed_status=candidate.status,
                claimed_objective=candidate.objective,
                recomputed_objective=value,
                violations=violations,
                feasible=feasible,
                accepted=not violations,
                best_found=False,
                proven_optimal=not violations and value == bound,
            )
        )
    scores = [
        r.recomputed_objective for r in results if r.accepted and r.recomputed_objective is not None
    ]
    best = (min(scores) if graph is None else max(scores)) if scores else None
    if monotonic() >= deadline:
        raise TimeoutError
    return Evaluation(
        problem_id=doc.problem_id,
        problem_digest=digest,
        direction="minimize" if graph is None else "maximize",
        objective_bound=bound,
        bound_method="independent_assignment_minima"
        if graph is None
        else "edge_disjoint_triangles",
        best_objective=best,
        candidates=[
            r.model_copy(update={"best_found": r.accepted and r.recomputed_objective == best})
            for r in results
        ],
    )


def evaluate(repo: Executions, body: EvaluationRequest) -> Evaluation:
    with repo.db.session() as session:
        doc = require_confirmed(
            ProblemService(Problems(session, repo.tenant_id)), repo.user_id, body.problem_id
        )
    deadline = monotonic() + min(doc.policy.time_limit_seconds, 3)
    keys = {item.execution_id for item in body.candidates if isinstance(item, Reference)}
    return compare(doc, body, repo.for_evaluation(keys), deadline)
