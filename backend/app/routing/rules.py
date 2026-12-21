"""Static compatibility filters shared by the benchmark runner and router."""

from app.schemas.documents import StoredDocument
from app.schemas.quantum import Options
from app.schemas.routing import Candidate
from app.services.features import extract
from app.solvers.registry import SolverRegistry


def vector(doc: StoredDocument) -> list[float]:
    f = extract(doc)
    c = f.cloud
    return [
        float(x)
        for x in (
            f.variable_count,
            f.constraint_count,
            f.constraint_nonzeros,
            f.constraint_density or 0,
            f.graph_nodes or 0,
            f.graph_edges or 0,
            c.workload_count if c else 0,
            c.resource_count if c else 0,
            c.cpu_utilization if c else 0,
            c.memory_utilization if c else 0,
            c.region_compatibility if c else 0,
            c.affinity_count + c.anti_affinity_count if c else 0,
            doc.policy.time_limit_seconds,
            doc.policy.max_relative_gap,
        )
    ]


def offers(
    registry: SolverRegistry, doc: StoredDocument, opts: Options
) -> tuple[list[Candidate], dict[str, str]]:
    accepted = []
    rejected: dict[str, str] = {}
    for entry in registry.catalog():
        if not entry.available:
            rejected[entry.id] = entry.reason
            continue
        solver = registry.resolve(entry.id)
        if doc.problem.kind not in entry.problem_types or not isinstance(doc, solver.input_model):
            rejected[entry.id] = "Incompatible problem type or input schema"
            continue
        offer = solver.assess(doc, opts)
        if isinstance(offer, str):
            rejected[entry.id] = offer
        elif entry.backend.paid and (
            not opts.allow_paid
            or not opts.max_cost_usd
            or doc.policy.currency != "USD"
            or offer.cost_usd <= 0
            or offer.cost_usd > min(doc.policy.budget, opts.max_cost_usd)
        ):
            rejected[entry.id] = "Paid execution not authorized within budget"
        else:
            accepted.append(offer)
    accepted.sort(key=lambda c: (c.cost_usd, c.solver_id != "ortools-cp-sat", c.solver_id))
    return accepted, rejected
