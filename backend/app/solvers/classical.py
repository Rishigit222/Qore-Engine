"""Exact placement solvers over the explicit QX-IR 1.1 binary matrix profile."""

from abc import abstractmethod
from importlib.metadata import version as installed_version
from itertools import product
from time import monotonic
from typing import ClassVar

from ortools.sat.python import cp_model as cp

from app.schemas.documents import CloudProblem, StoredDocument
from app.schemas.executions import Outcome
from app.schemas.quantum import Options
from app.schemas.routing import Candidate
from app.solvers.contracts import Backend, Capabilities, Limits, Solver


class Unsupported(ValueError):
    """The confirmed model is outside this adapter's supported profile."""


MAX_SECONDS = 60
MAX_PAIRS = 4096
MAX_ROWS = 1024


def check_profile(problem: StoredDocument) -> CloudProblem:
    if (
        not isinstance(problem, CloudProblem)
        or problem.objective is None
        or problem.objective.direction != "minimize"
        or problem.data
    ):
        raise Unsupported
    data = problem.placement
    n, m = len(data.workloads), len(data.resources)
    if (
        n * m > MAX_PAIRS
        or len(problem.constraints) > MAX_ROWS
        or len(data.affinities) * m > 20000
        or sum(len(c.coefficients) for c in problem.constraints) > 50000
    ):
        raise Unsupported
    keys = {f"x_{i}_{j}" for i in range(n) for j in range(m)}
    if keys != {v.name for v in problem.variables} or any(
        v.type != "binary" for v in problem.variables
    ):
        raise Unsupported
    prices = problem.objective.coefficients
    if prices.keys() != keys or any(
        not isinstance(c, int) or not 0 < c <= 10**9 for c in prices.values()
    ):
        raise Unsupported
    for row in problem.constraints:
        if any(
            not isinstance(c, int) or abs(c) > 10**9 for c in (*row.coefficients.values(), row.rhs)
        ):
            raise Unsupported
    return problem


class PlacementSolver(Solver):
    key: ClassVar[str]
    version: ClassVar[str]
    extra: ClassVar[tuple[str, ...]] = ()

    @property
    def capabilities(self) -> Capabilities:
        return Capabilities(
            id=self.key,
            version=self.version,
            problem_types=("optimization",),
            variable_types=("binary",),
            backend=Backend(id="local.cpu", kind="cpu", hardware=("CPU",), paid=False),
            limits=Limits(
                max_variables=MAX_PAIRS,
                max_constraints=MAX_ROWS,
                max_time_seconds=MAX_SECONDS,
                restrictions=(
                    "QX-IR 1.1.0 binary x_i_j matrix with positive integer assignment prices",
                    "Integer rows, no data refs, 50000 terms, 20000 affinity checks",
                    *self.extra,
                ),
            ),
            verification_requirements=(
                "assignment",
                "cpu",
                "memory",
                "region",
                "affinity",
                "linear constraints",
                "objective",
            ),
        )

    @property
    def input_model(self) -> type[CloudProblem]:
        return CloudProblem

    def unavailable_reason(self) -> None:
        return None

    def assess(self, problem: StoredDocument, options: Options) -> Candidate | str:
        try:
            check_profile(problem)
        except Unsupported:
            return "Requires supported binary placement and integer costs within solver limits"
        return self.offer(problem, 0.0, "Local exact placement solver with a bounded search")

    def solve(self, problem: StoredDocument) -> Outcome:
        deadline = monotonic() + min(MAX_SECONDS, problem.policy.time_limit_seconds)
        doc = check_profile(problem)
        return self.search(doc, deadline)

    @abstractmethod
    def search(self, doc: CloudProblem, deadline: float) -> Outcome: ...


class CpSat(PlacementSolver):
    key = "ortools-cp-sat"
    version = installed_version("ortools")

    def search(self, doc: CloudProblem, deadline: float) -> Outcome:
        model = cp.CpModel()
        data = doc.placement
        variables = {v.name: model.new_bool_var(v.name) for v in doc.variables}
        matrix = {
            w.name: [variables[f"x_{i}_{j}"] for j in range(len(data.resources))]
            for i, w in enumerate(data.workloads)
        }
        for w in data.workloads:
            model.add_exactly_one(matrix[w.name])
            for j, r in enumerate(data.resources):
                if r.region not in w.allowed_regions:
                    model.add(matrix[w.name][j] == 0)
        for j, r in enumerate(data.resources):
            model.add(
                sum(w.cpu_millicores * matrix[w.name][j] for w in data.workloads)
                <= r.cpu_millicores
            )
            model.add(sum(w.memory_mib * matrix[w.name][j] for w in data.workloads) <= r.memory_mib)
        for rule in data.affinities:
            for a, b in zip(matrix[rule.left], matrix[rule.right], strict=True):
                model.add(a == b if rule.kind == "affinity" else a + b <= 1)
        for row in doc.constraints:
            lhs = sum(int(c) * variables[k] for k, c in row.coefficients.items())
            rhs = int(row.rhs)
            if row.operator == "==":
                model.add(lhs == rhs)
            elif row.operator == "<=":
                model.add(lhs <= rhs)
            else:
                model.add(lhs >= rhs)
        if doc.objective is None:
            raise Unsupported
        model.minimize(sum(int(c) * variables[k] for k, c in doc.objective.coefficients.items()))
        engine = cp.CpSolver()
        engine.parameters.num_search_workers = 1
        remaining = deadline - monotonic()
        if remaining <= 0:
            return Outcome(status="TIMEOUT")
        engine.parameters.max_time_in_seconds = remaining
        status = engine.solve(model)
        if status == cp.INFEASIBLE:
            return Outcome(status="INFEASIBLE")
        if status == cp.UNKNOWN:
            return Outcome(status="TIMEOUT" if monotonic() >= deadline else "UNKNOWN")
        if status not in (cp.FEASIBLE, cp.OPTIMAL):
            return Outcome(status="ERROR", reason="invalid_model")
        assignment = {
            name: data.resources[j].name
            for name, bits in matrix.items()
            for j, bit in enumerate(bits)
            if engine.value(bit)
        }
        return Outcome(
            status="OPTIMAL" if status == cp.OPTIMAL else "FEASIBLE",
            assignment=assignment,
            objective=round(engine.objective_value),
        )


class Enumeration(PlacementSolver):
    key = "exact-enumeration"
    version = "1.0.0"

    def assess(self, problem: StoredDocument, options: Options) -> Candidate | str:
        offer = super().assess(problem, options)
        if (
            isinstance(problem, CloudProblem)
            and len(problem.placement.resources) ** len(problem.placement.workloads) > 100000
        ):
            return "Exceeds 100000 assignment combinations"
        return offer

    extra = ("At most 100000 assignment combinations",)

    def search(self, doc: CloudProblem, deadline: float) -> Outcome:
        data = doc.placement
        jobs, hosts = data.workloads, data.resources
        if len(hosts) ** len(jobs) > 100000 or doc.objective is None:
            raise Unsupported
        prices = doc.objective.coefficients
        best: int | None = None
        solution: dict[str, str] | None = None
        for picks in product(range(len(hosts)), repeat=len(jobs)):
            if monotonic() >= deadline:
                if solution is None:
                    return Outcome(status="TIMEOUT")
                return Outcome(
                    status="FEASIBLE", assignment=solution, objective=best, reason="time_limit"
                )
            if any(hosts[j].region not in jobs[i].allowed_regions for i, j in enumerate(picks)):
                continue
            assigned = {jobs[i].name: j for i, j in enumerate(picks)}
            if any(
                (assigned[r.left] == assigned[r.right]) != (r.kind == "affinity")
                for r in data.affinities
            ):
                continue
            if any(
                sum(jobs[i].cpu_millicores for i, k in enumerate(picks) if k == j)
                > host.cpu_millicores
                or sum(jobs[i].memory_mib for i, k in enumerate(picks) if k == j) > host.memory_mib
                for j, host in enumerate(hosts)
            ):
                continue
            active = [f"x_{i}_{j}" for i, j in enumerate(picks)]
            for row in doc.constraints:
                lhs = sum(row.coefficients.get(k, 0) for k in active)
                if (
                    (row.operator == "==" and lhs != row.rhs)
                    or (row.operator == "<=" and lhs > row.rhs)
                    or (row.operator == ">=" and lhs < row.rhs)
                ):
                    break
            else:
                cost = sum(int(prices[k]) for k in active)
                if best is None or cost < best:
                    best = cost
                    solution = {name: hosts[j].name for name, j in assigned.items()}
        if solution is None:
            return Outcome(status="INFEASIBLE")
        return Outcome(status="OPTIMAL", assignment=solution, objective=best)
