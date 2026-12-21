"""Minimize minus weighted cut. Each upper-triangular term appears once."""

from time import monotonic

from app.schemas.documents import StoredDocument
from app.schemas.problems import Graph, QXProblem
from app.schemas.quantum import Baseline, Qubo


class InvalidGraph(ValueError):
    """Outside the supported Max-Cut profile."""


def remaining(deadline: float) -> float:
    seconds = deadline - monotonic()
    if seconds <= 0:
        raise TimeoutError
    return seconds


def graph_for(problem: StoredDocument, qubits: int | None) -> Graph:
    graph = problem.problem
    if (
        not isinstance(problem, QXProblem)
        or not isinstance(graph, Graph)
        or graph.operation not in {"max_cut", "maxcut"}
        or graph.directed
        or problem.constraints
        or problem.objective
        or problem.variables
        or problem.data
        or not 2 <= len(graph.nodes) <= 10
        or qubits not in (None, len(graph.nodes))
        or not 1 <= len(graph.edges) <= 45
    ):
        raise InvalidGraph
    seen = set()
    for e in graph.edges:
        pair = frozenset((e.source, e.target))
        if (
            len(pair) != 2
            or pair in seen
            or not isinstance(e.weight, int)
            or not 1 <= e.weight <= 1000000
        ):
            raise InvalidGraph
        seen.add(pair)
    return graph


def build_qubo(graph: Graph) -> Qubo:
    index = {node: i for i, node in enumerate(graph.nodes)}
    linear = [0] * len(index)
    quadratic = []
    for edge in graph.edges:
        i, j = sorted((index[edge.source], index[edge.target]))
        w = int(edge.weight)
        linear[i] -= w
        linear[j] -= w
        quadratic.append((i, j, 2 * w))
    return Qubo(nodes=graph.nodes, diagonal=linear, interactions=quadratic)


def energy(q: Qubo, bits: str) -> int:
    if len(bits) != len(q.nodes) or set(bits) - {"0", "1"}:
        raise ValueError("Invalid bitstring")
    return sum(c for i, c in enumerate(q.diagonal) if bits[i] == "1") + sum(
        c for i, j, c in q.interactions if bits[i] == bits[j] == "1"
    )


def cut(graph: Graph, bits: str) -> int:
    side = dict(zip(graph.nodes, bits, strict=True))
    if set(bits) - {"0", "1"}:
        raise ValueError("Nonbinary sample")
    return sum(int(edge.weight) for edge in graph.edges if side[edge.source] != side[edge.target])


def baseline(graph: Graph, deadline: float) -> Baseline:
    start = monotonic()
    best = -1
    witness = ""
    n = len(graph.nodes)
    # Pin the first vertex because complementing all bits preserves every cut.
    for mask in range(1 << (n - 1)):
        remaining(deadline)
        bits = format(mask, f"0{n}b")
        value = cut(graph, bits)
        if value > best:
            best, witness = value, bits
    return Baseline(optimum=best, bits=witness, elapsed_seconds=monotonic() - start)
