from uuid import uuid4

from app.compiler.confirmation import fingerprint
from app.repositories.executions import Executions
from app.repositories.experiments import Memory
from app.repositories.routing import Evidence
from app.routing.benchmarks import reviewed
from app.routing.learning import rank
from app.routing.rules import offers, vector
from app.schemas.routing import Decision, RouteRequest
from app.solvers.registry import SolverRegistry


def decide(repo: Executions, registry: SolverRegistry, request: RouteRequest) -> Decision:
    doc = reviewed(repo, request.problem_id)
    items, excluded = offers(registry, doc, request.quantum_options)
    model_version = None
    explanation = "No compatible solver within policy and backend limits."
    if items:
        explanation = (
            "Fixed rules prefer lower provider fees, then CP-SAT, then solver ID. "
            "Performance and uncertainty are unknown."
        )
    if len(items) > 1:
        try:
            model = Evidence(repo).latest()
            if model:
                ranked = rank(model, items, vector(doc))
                if ranked:
                    items = ranked
                    model_version = model.version
                    explanation = (
                        "Ranked by predicted optimality, reliability, runtime and cost. "
                        "Uncertainty is held-out mean absolute utility error."
                    )
        except (ValueError, ImportError, KeyError, RuntimeError, OSError):
            explanation += " Model unavailable or incompatible."
    decision = Decision(
        decision_id=uuid4(),
        problem_id=doc.problem_id,
        problem_digest=fingerprint(doc),
        strategy="lightgbm" if model_version else "rule_based",
        model_version=model_version,
        selected=items[0] if items else None,
        alternatives=items[1:],
        excluded=excluded,
        explanation=explanation,
        quantum_suitable=any(
            registry.resolve(item.solver_id).capabilities.backend.kind
            in {"quantum_simulator", "qpu", "hybrid"}
            for item in items
        ),
    )
    options = request.quantum_options
    if "seed" not in options.model_fields_set and doc.metadata.seed is not None:
        options = options.model_copy(update={"seed": doc.metadata.seed % 2**32})
    Memory(repo).remember(decision, options)
    return decision
