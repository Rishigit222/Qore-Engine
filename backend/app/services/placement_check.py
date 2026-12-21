"""Independent candidate check over the original QX-IR, without solver helpers."""

from app.schemas.documents import CloudProblem
from app.schemas.evaluations import Violation
from app.schemas.executions import Outcome


def check_placement(
    problem: CloudProblem, assignment: dict[str, str]
) -> tuple[int | None, list[Violation]]:
    """Return the selected matrix cost and all violated constraint categories."""
    data = problem.placement
    objective = problem.objective
    if objective is None or set(assignment) != {w.name for w in data.workloads}:
        return None, ["assignment_keys"]
    resources = {r.name: r for r in data.resources}
    if set(assignment.values()) - resources.keys():
        return None, ["unknown_resource"]
    failures: set[Violation] = set()
    cpu = dict.fromkeys(resources, 0)
    memory = cpu.copy()
    chosen = set()
    indices = {r.name: i for i, r in enumerate(data.resources)}
    for index, w in enumerate(data.workloads):
        name = assignment[w.name]
        if resources[name].region not in w.allowed_regions:
            failures.add("region")
        cpu[name] += w.cpu_millicores
        memory[name] += w.memory_mib
        if cpu[name] > resources[name].cpu_millicores:
            failures.add("cpu")
        if memory[name] > resources[name].memory_mib:
            failures.add("memory")
        chosen.add(f"x_{index}_{indices[name]}")
    for rule in data.affinities:
        together = assignment[rule.left] == assignment[rule.right]
        if together != (rule.kind == "affinity"):
            failures.add(rule.kind)
    for row in problem.constraints:
        lhs = sum(value for key, value in row.coefficients.items() if key in chosen)
        if not {"==": lhs == row.rhs, "<=": lhs <= row.rhs, ">=": lhs >= row.rhs}[row.operator]:
            failures.add("linear_constraint")
    cost = sum(int(objective.coefficients[k]) for k in chosen)
    return cost, sorted(failures)


def verify(problem: CloudProblem, candidate: Outcome) -> bool:
    if candidate.assignment is None:
        return False
    cost, violations = check_placement(problem, candidate.assignment)
    return not violations and candidate.objective == cost
