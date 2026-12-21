"""App-local registration and fail-closed lookup, without provider imports."""

from collections.abc import Iterable

from app.solvers.contracts import Available, Entry, Solver, Unavailable

PLANNED = ("ortools-cp-sat", "pennylane-qaoa", "braket")


class SolverUnavailable(LookupError):
    """The requested ID has no usable implementation."""


class SolverRegistry:
    def __init__(self, solvers: Iterable[Solver] = (), *, planned: Iterable[str] = PLANNED) -> None:
        self._solvers: dict[str, Solver] = {}
        self._planned = {
            key: Unavailable(id=key, available=False, reason="not_implemented") for key in planned
        }
        for solver in solvers:
            if not isinstance(solver, Solver):
                raise TypeError("Expected a Solver implementation")
            key = solver.capabilities.id
            if key in self._solvers:
                raise ValueError(f"Duplicate solver ID: {key}")
            self._solvers[key] = solver
            self._planned.pop(key, None)

    @staticmethod
    def _describe(key: str, solver: Solver) -> Entry:
        metadata = solver.capabilities
        if metadata.id != key:
            raise ValueError("Solver ID changed after registration")
        unavailable = solver.unavailable_reason()
        if unavailable is not None:
            return Unavailable(id=key, available=False, reason=unavailable)
        return Available(
            **metadata.model_dump(),
            available=True,
            input_schema=solver.input_model.model_json_schema(),
            supports_cost_estimation=callable(solver.estimate_cost),
            supports_quality_estimation=callable(solver.estimate_quality),
        )

    def catalog(self) -> list[Entry]:
        entries: dict[str, Entry] = dict(self._planned)
        for key, solver in self._solvers.items():
            entries[key] = self._describe(key, solver)
        return [entries[key] for key in sorted(entries)]

    def resolve(self, key: str) -> Solver:
        solver = self._solvers.get(key)
        if solver is None or not self._describe(key, solver).available:
            raise SolverUnavailable(key)
        return solver
