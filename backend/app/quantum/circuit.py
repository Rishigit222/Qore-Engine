"""Depth-p QAOA for minimizing -cut. Constants contribute only a global phase."""

from collections.abc import Iterator
from importlib import import_module
from math import pi
from typing import Any

import numpy as np

from app.quantum.maxcut import energy, remaining
from app.schemas.quantum import Options, Qubo


def gates(q: Qubo, angles: list[float]) -> Iterator[tuple[str, list[int], float]]:
    scale = max(c for _, _, c in q.interactions) / 2
    for gamma, beta in zip(angles[::2], angles[1::2], strict=True):
        for i, j, c in q.interactions:
            yield "zz", [i, j], gamma * c / (2 * scale)
        for i in range(len(q.nodes)):
            yield "rx", [i], 2 * beta


def circuit(q: Qubo, angles: list[float], seed: int, shots: int | None) -> Any:
    qml = import_module("pennylane")
    n = len(q.nodes)
    device = qml.device("default.qubit", wires=n, seed=seed)

    def run() -> Any:
        for wire in range(n):
            qml.Hadamard(wires=wire)
        for name, wires, angle in gates(q, angles):
            if name == "zz":
                qml.IsingZZ(angle, wires=wires)
            else:
                qml.RX(angle, wires=wires[0])
        return qml.probs(wires=range(n)) if shots is None else qml.sample(wires=range(n))

    node = qml.QNode(run, device, interface=None, diff_method=None)
    if shots is not None:
        node = qml.set_shots(node, shots=shots)
    return node()


def optimize(q: Qubo, opts: Options, deadline: float) -> list[float]:
    n = len(q.nodes)
    costs = np.array([energy(q, format(i, f"0{n}b")) for i in range(1 << n)])
    rng = np.random.default_rng(opts.seed)
    best = [0.5, -pi / 8] * opts.depth
    score = float("inf")
    for step in range(opts.evaluations):
        remaining(deadline)
        proposal = best.copy()
        if opts.optimizer == "random_search":
            proposal = rng.uniform(-pi, pi, 2 * opts.depth).tolist()
        elif step:
            k = step - 1
            proposal[(k // 2) % len(best)] += (
                (-1 if k % 2 else 1) * 0.4 / (1 + k // (2 * len(best)))
            )
        value = float(np.dot(costs, circuit(q, proposal, opts.seed, None)))
        if value < score:
            best, score = proposal, value
    return best


def local_samples(q: Qubo, angles: list[float], opts: Options) -> list[str]:
    samples = circuit(q, angles, opts.seed, opts.shots)
    return [
        "".join(str(int(bit)) for bit in row)
        for row in np.asarray(samples).reshape(opts.shots, len(q.nodes))
    ]
