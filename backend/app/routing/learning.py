"""Offline paired placement training. Never train on a decision request."""

from collections import defaultdict
from importlib import import_module
from importlib.metadata import version
from statistics import mean
from time import monotonic
from uuid import UUID, uuid4

import numpy as np

from app.repositories.routing import Evidence
from app.schemas.routing import Artifact, Candidate, Observation, Prediction
from app.solvers.classical import CpSat, Enumeration

MIN_GROUPS = 50
PAIR = (CpSat.key, Enumeration.key)


def signature(item: Candidate | Observation) -> str:
    return f"{item.solver_id}:{item.solver_version}:{item.backend_id}"


def targets(row: Observation) -> tuple[float, float, float]:
    # A verified optimum is stronger evidence than a feasible incumbent.
    quality = float(row.verified and row.status == "OPTIMAL")
    reliable = float(row.verified or row.status == "INFEASIBLE")
    return quality, row.runtime_seconds, reliable


def utility(values: tuple[float, float, float], limit: int, cost: float) -> float:
    quality, seconds, reliability = values
    return 0.4 * quality + 0.3 * reliability + 0.2 * max(0, 1 - seconds / limit) + 0.1 / (1 + cost)


def pairs(rows: list[Observation]) -> list[list[Observation]]:
    batches: dict[UUID, dict[str, Observation]] = defaultdict(dict)
    current = {CpSat.key: CpSat.version, Enumeration.key: Enumeration.version}
    for row in rows:
        if current.get(row.solver_id) == row.solver_version and row.backend_id == "local.cpu":
            batches[row.batch][row.solver_id] = row
    groups: dict[str, list[Observation]] = {}
    for batch in batches.values():
        if set(batch) == set(PAIR):
            a, b = (batch[k] for k in PAIR)
            if a.group == b.group and a.features == b.features:
                groups.setdefault(a.group, [a, b])
    return [groups[key] for key in sorted(groups)]


def check(deadline: float) -> None:
    if monotonic() >= deadline:
        raise TimeoutError


def supported(features: list[float], low: list[float], high: list[float]) -> bool:
    return all(a <= x <= b for x, a, b in zip(features, low, high, strict=True))


def train(rows: list[Observation], deadline: float) -> Artifact | None:
    data = pairs(rows)
    if len(data) < MIN_GROUPS:
        return None
    check(deadline)
    lgb = import_module("lightgbm")
    hold = data[::5]
    fit = [pair for i, pair in enumerate(data) if i % 5]
    matrix = np.asarray([pair[0].features for pair in fit])
    minimum = matrix.min(axis=0).tolist()
    maximum = matrix.max(axis=0).tolist()
    trees: dict[str, list[str]] = {}
    errors = {}
    predictions = []
    for idx, key in enumerate(PAIR):
        x = np.asarray([pair[idx].features for pair in fit])
        test = np.asarray([pair[idx].features for pair in hold])
        trees[key] = []
        outputs = []
        for column in range(3):
            check(deadline)
            y = np.asarray([targets(pair[idx])[column] for pair in fit])
            model = lgb.train(
                {
                    "objective": "regression",
                    "num_threads": 1,
                    "verbosity": -1,
                    "min_data_in_leaf": 5,
                    "num_leaves": 7,
                    "deterministic": True,
                    "force_col_wise": True,
                },
                lgb.Dataset(x, label=y),
                num_boost_round=24,
            )
            trees[key].append(model.model_to_string())
            outputs.append(model.predict(test, num_threads=1))
        scores = [
            utility(
                (float(q), float(t), float(r)), pair[idx].time_limit_seconds, pair[idx].cost_usd
            )
            for q, t, r, pair in zip(*outputs, hold, strict=True)
        ]
        errors[key] = mean(
            abs(score - actual(pair[idx])) for score, pair in zip(scores, hold, strict=True)
        )
        predictions.append(scores)
    check(deadline)
    chosen = [
        pair[
            int(
                supported(pair[0].features, minimum, maximum)
                and predictions[1][i] > predictions[0][i]
            )
        ]
        for i, pair in enumerate(hold)
    ]
    return Artifact(
        version=uuid4(),
        library=version("lightgbm"),
        signatures=[signature(row) for row in data[0]],
        minimum=minimum,
        maximum=maximum,
        training_groups=len(fit),
        holdout_groups=len(hold),
        baseline_score=mean(actual(pair[0]) for pair in hold),
        model_score=mean(actual(row) for row in chosen),
        errors=errors,
        trees=trees,
        batches=[pair[0].batch for pair in data],
    )


def actual(row: Observation) -> float:
    return utility(targets(row), row.time_limit_seconds, row.cost_usd)


def retrain(store: Evidence) -> Artifact | None:
    artifact = train(store.observations(), monotonic() + 30)
    if artifact:
        store.save(artifact)
    return artifact


def retrain_shared(store: Evidence, tenant: UUID, user: UUID) -> Artifact | None:
    deadline = monotonic() + 30
    local = store.observations()
    with store.shared_training(tenant, user) as (grant, rows):
        model = train(local + rows, deadline)
        if model is None:
            return None
        model = model.model_copy(update={"grant": grant})
        store.save(model)
        return model


def rank(model: Artifact, items: list[Candidate], features: list[float]) -> list[Candidate] | None:
    if (
        model.model_score <= model.baseline_score
        or not supported(features, model.minimum, model.maximum)
        or model.holdout_groups < 10
        or model.training_groups < 40
        or model.signatures != [signature(item) for item in items]
        or model.library != version("lightgbm")
    ):
        return None
    lgb = import_module("lightgbm")
    ranked = []
    for item in items:
        q, t, r = [
            float(lgb.Booster(model_str=tree).predict(np.asarray([features]), num_threads=1)[0])
            for tree in model.trees[item.solver_id]
        ]
        pred = Prediction(
            quality=q, runtime_seconds=t, reliability=r, uncertainty=model.errors[item.solver_id]
        )
        score = utility((q, t, r), item.time_limit_seconds, item.cost_usd)
        ranked.append(item.model_copy(update={"prediction": pred, "score": score}))
    return sorted(ranked, key=lambda item: item.score or 0, reverse=True)
