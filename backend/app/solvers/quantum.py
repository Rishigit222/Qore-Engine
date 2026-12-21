from datetime import UTC, datetime
from importlib.metadata import version
from time import monotonic
from uuid import UUID, uuid4

from app.compiler.confirmation import fingerprint
from app.config import BackendSettings
from app.quantum import braket, circuit
from app.quantum.maxcut import InvalidGraph, baseline, build_qubo, cut, energy, graph_for, remaining
from app.schemas.documents import StoredDocument
from app.schemas.executions import Outcome
from app.schemas.problems import QXProblem
from app.schemas.quantum import Details, Device, Mode, Options, QuantumExecution, Target
from app.schemas.routing import Candidate
from app.solvers.contracts import Backend, Capabilities, Limits, Solver, UnavailableReason
from app.solvers.registry import SolverRegistry, SolverUnavailable

TARGETS: dict[Target, tuple[str, Mode]] = {
    "pennylane-qaoa": ("pennylane.default-qubit", "simulator"),
    "braket-mock": ("braket.local-mock", "mock"),
    "braket": ("aws.braket.qpu", "qpu"),
}


def devices(registry: SolverRegistry) -> list[Device]:
    entries = {entry.id: entry for entry in registry.catalog()}
    return [
        Device(
            solver_id=key,
            backend_id=backend,
            mode=mode,
            paid=mode == "qpu",
            max_qubits=10,
            available=entry.available,
            reason=None if entry.available else entry.reason,
        )
        for key, (backend, mode) in TARGETS.items()
        if (entry := entries.get(key)) is not None
    ]


class QuantumSolver(Solver):
    def __init__(self, key: Target, config: BackendSettings):
        self.key = key
        self.config = config
        self.backend, self.mode = TARGETS[key]

    @property
    def input_model(self) -> type[QXProblem]:
        return QXProblem

    @property
    def capabilities(self) -> Capabilities:
        paid = self.mode == "qpu"
        return Capabilities(
            id=self.key,
            version="1.0.0",
            problem_types=("graph",),
            variable_types=(),
            backend=Backend(
                id=self.backend,
                kind="qpu" if paid else "quantum_simulator",
                hardware=("CPU", "QPU") if paid else ("CPU",),
                paid=paid,
            ),
            limits=Limits(
                max_qubits=10,
                max_time_seconds=60,
                restrictions=("Undirected simple Max-Cut with positive integer weights",),
            ),
            verification_requirements=(
                "Rescore sampled partition against input edges and exact baseline",
            ),
        )

    def unavailable_reason(self) -> UnavailableReason | None:
        if not self.config.quantum_enabled or (
            self.mode == "qpu" and not self.config.braket_enabled
        ):
            return "disabled"
        return None

    def assess(self, problem: StoredDocument, options: Options) -> Candidate | str:
        if self.mode == "mock":
            return "Mock adapters are excluded from recommendations"
        try:
            graph_for(problem, options.qubits)
        except InvalidGraph:
            return "Requires supported undirected Max-Cut and matching qubits"
        if not problem.policy.allow_quantum:
            return "Quantum execution prohibited by policy"
        if self.mode == "qpu":
            try:
                cost = braket.quote(self.config, problem.policy, options)
            except PermissionError:
                return "Hardware permission, explicit opt-in or USD budget insufficient"
            return self.offer(
                problem, cost, "Configured QPU sampling within estimated spending caps"
            )
        return self.offer(problem, 0.0, "Local QAOA simulation with exact Max-Cut baseline")

    def solve(
        self, problem: StoredDocument, *, options: Options | None = None, job_id: UUID | None = None
    ) -> QuantumExecution:
        if self.unavailable_reason():
            raise SolverUnavailable
        opts = options or Options(seed=(problem.metadata.seed or 0) % 2**32)
        graph = graph_for(problem, opts.qubits)
        policy = problem.policy
        if not policy.allow_quantum:
            raise PermissionError
        paid = self.mode == "qpu"
        cost = braket.quote(self.config, policy, opts) if paid else 0.0
        started = datetime.now(UTC)
        start = monotonic()
        limit = min(policy.time_limit_seconds, 60)
        deadline = start + limit
        q = build_qubo(graph)
        hardware = braket.Hardware()
        details = Details(
            mode=self.mode,
            options=opts,
            qubits=len(graph.nodes),
            qubo=q,
            estimated_cost_usd=cost,
            device_arn=self.config.braket_device_arn if paid else None,
            simulator_version=version("pennylane"),
            braket_sdk_version=version("amazon-braket-sdk") if self.mode != "simulator" else None,
        )
        try:
            exact = baseline(graph, deadline)
            details = details.model_copy(update={"baseline": exact})
            angles = circuit.optimize(q, opts, deadline)
            details = details.model_copy(update={"angles": angles})
            remaining(deadline)
            if paid:
                samples = hardware.sample(self.config, policy, details, deadline, job_id)
            elif self.mode == "mock":
                samples = braket.mock_samples(q, angles, opts)
            else:
                samples = circuit.local_samples(q, angles, opts)
            remaining(deadline)
            if len(samples) != opts.shots:
                raise ValueError
            bits = min(samples, key=lambda s: energy(q, s))
            value = cut(graph, bits)
            gap = exact.optimum - value
            if value != -energy(q, bits) or gap < 0:
                raise ValueError
            remaining(deadline)
            details = details.model_copy(update={"absolute_gap": gap})
            if gap > policy.max_relative_gap * exact.optimum:
                result = Outcome(status="UNKNOWN", reason="quality_target_missed")
            else:
                result = Outcome(
                    status="FEASIBLE",
                    objective=value,
                    assignment=dict(zip(graph.nodes, bits, strict=True)),
                )
        except TimeoutError:
            result = Outcome(status="TIMEOUT", reason="deadline_exceeded")
        except Exception:
            result = Outcome(status="ERROR", reason="quantum_execution_failed")
        return QuantumExecution(
            execution_id=uuid4(),
            problem_id=problem.problem_id,
            problem_digest=fingerprint(problem),
            solver_id=self.key,
            solver_version=self.capabilities.version,
            backend_id=self.backend,
            started_at=started,
            elapsed_seconds=monotonic() - start,
            time_limit_seconds=limit,
            compute_budget=policy.budget,
            currency=policy.currency,
            verified=result.status == "FEASIBLE",
            result=result,
            quantum=details.model_copy(update={"task_arn": hardware.task_arn}),
        )
