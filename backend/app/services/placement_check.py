"""Independent candidate check over the original QX-IR, without solver helpers."""

from app.schemas.documents import CloudProblem
from app.schemas.executions import Outcome


def verify(problem: CloudProblem, candidate: Outcome) -> bool:
    assignment = candidate.assignment
    objective = problem.objective
    data = problem.placement
    if (
        assignment is None
        or objective is None
        or set(assignment) != {w.name for w in data.workloads}
    ):
        return False
    resources = {r.name: r for r in data.resources}
    cpu = dict.fromkeys(resources, 0)
    memory = cpu.copy()
    chosen = set()
    indices = {r.name: i for i, r in enumerate(data.resources)}
    for index, w in enumerate(data.workloads):
        name = assignment[w.name]
        if name not in resources or resources[name].region not in w.allowed_regions:
            return False
        cpu[name] += w.cpu_millicores
        memory[name] += w.memory_mib
        if cpu[name] > resources[name].cpu_millicores or memory[name] > resources[name].memory_mib:
            return False
        chosen.add(f"x_{index}_{indices[name]}")
    for rule in data.affinities:
        together = assignment[rule.left] == assignment[rule.right]
        if together != (rule.kind == "affinity"):
            return False
    for row in problem.constraints:
        lhs = sum(value for key, value in row.coefficients.items() if key in chosen)
        if not {"==": lhs == row.rhs, "<=": lhs <= row.rhs, ">=": lhs >= row.rhs}[row.operator]:
            return False
    return candidate.objective == sum(objective.coefficients[k] for k in chosen)
