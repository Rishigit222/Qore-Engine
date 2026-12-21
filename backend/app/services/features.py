"""Pure structural analysis without inference, remote data access or solver execution."""

from collections import Counter
from hashlib import sha256

from app.schemas.documents import CloudProblem, StoredDocument
from app.schemas.features import CloudFeatures, Features, Placement
from app.schemas.problems import Graph


def cloud_features(data: Placement) -> CloudFeatures:
    workloads, resources = data.workloads, data.resources
    cpu = sum(w.cpu_millicores for w in workloads)
    memory = sum(w.memory_mib for w in workloads)
    available_cpu = sum(r.cpu_millicores for r in resources)
    available_memory = sum(r.memory_mib for r in resources)
    regions = Counter(r.region for r in resources)
    compatible = {w.name: sum(regions[key] for key in set(w.allowed_regions)) for w in workloads}
    affinity = sum(rule.kind == "affinity" for rule in data.affinities)
    return CloudFeatures(
        workload_count=len(workloads),
        resource_count=len(resources),
        required_cpu_millicores=cpu,
        required_memory_mib=memory,
        available_cpu_millicores=available_cpu,
        available_memory_mib=available_memory,
        cpu_utilization=cpu / available_cpu,
        memory_utilization=memory / available_memory,
        region_compatible_counts=compatible,
        region_compatibility=sum(compatible.values()) / (len(workloads) * len(resources)),
        affinity_count=affinity,
        anti_affinity_count=len(data.affinities) - affinity,
    )


def effective_placement(problem: StoredDocument, snapshot: Placement | None) -> Placement | None:
    if snapshot is None and isinstance(problem, CloudProblem):
        return problem.placement
    return snapshot


def extract(problem: StoredDocument, placement: Placement | None = None) -> Features:
    placement = effective_placement(problem, placement)
    n, m = len(problem.variables), len(problem.constraints)
    objective = problem.objective
    terms = len(objective.coefficients) if objective else 0
    entries = sum(len(c.coefficients) for c in problem.constraints)
    graph = problem.problem if isinstance(problem.problem, Graph) else None
    graph_size = len(graph.nodes) + len(graph.edges) if graph else 0
    source = placement.model_dump_json() if placement else "null"
    return Features(
        problem_id=problem.problem_id,
        input_digest=sha256(source.encode()).hexdigest(),
        variable_count=n,
        constraint_count=m,
        variable_types=dict(Counter(v.type for v in problem.variables)),
        constraint_nonzeros=entries,
        constraint_density=entries / (n * m) if n * m else None,
        sparsity=(n * m - entries) / (n * m) if n * m else None,
        objective_structure="linear" if objective else "absent",
        objective_direction=objective.direction if objective else None,
        objective_terms=terms,
        graph_nodes=len(graph.nodes) if graph else None,
        graph_edges=len(graph.edges) if graph else None,
        interaction_groups={
            c.name: sorted(c.coefficients) for c in problem.constraints if len(c.coefficients) > 1
        },
        estimated_formulation_units=n + m + entries + terms + graph_size,
        cloud=cloud_features(placement) if placement else None,
    )
