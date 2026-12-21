"""Compose account-owned experiment history from the authoritative records."""

import json
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import DateTime, Float, and_, case, cast, func, literal, select, union_all

from app.models.execution import ExecutionRow as E
from app.models.experiments import DecisionRow as D
from app.models.job import JobRow as J
from app.models.routing import BenchmarkRow as B
from app.repositories.executions import Executions
from app.schemas.experiments import BenchmarkMetrics, Kind, RoutingMetrics, Summary
from app.schemas.quantum import Options
from app.schemas.routing import Decision, Observation


class Memory:
    def __init__(self, repo: Executions):
        self.repo = repo
        self.tenant = repo.tenant_id
        self.user = repo.user_id

    def remember(self, value: Decision, options: Options) -> None:
        with self.repo.db.session() as session, session.begin():
            session.add(
                D(
                    tenant_id=self.tenant,
                    user_id=self.user,
                    decision_id=value.decision_id,
                    problem_id=value.problem_id,
                    digest=value.problem_digest,
                    created_at=datetime.now(UTC),
                    record=value.model_dump(mode="json"),
                    options=options.model_dump(mode="json"),
                )
            )

    def decision(self, key: UUID) -> tuple[Decision, Options] | None:
        with self.repo.db.session() as session:
            row = session.get(D, (self.tenant, self.user, key))
            if row is None:
                return None
            return Decision.model_validate_json(json.dumps(row.record)), Options.model_validate(
                row.options
            )

    def benchmark(self, key: UUID) -> Observation | None:
        with self.repo.db.session() as session:
            row = session.get(B, (self.tenant, self.user, key))
            return Observation.model_validate_json(json.dumps(row.record)) if row else None

    def page(
        self,
        limit: int,
        offset: int,
        kind: Kind | None = None,
        problem_id: UUID | None = None,
        key: UUID | None = None,
    ) -> list[Summary]:
        # A job already represents its execution. Offline benchmark runs and
        # legacy executions have no job and retain their original UUIDs.
        decisions = select(
            D.decision_id.label("experiment_id"),
            literal("decision").label("kind"),
            D.problem_id,
            D.digest.label("problem_digest"),
            D.created_at,
            D.record["selected"]["solver_id"].astext.label("solver_id"),
        ).where(D.tenant_id == self.tenant, D.user_id == self.user)
        jobs = select(
            J.job_id, literal("job"), J.problem_id, J.digest, J.created_at, J.solver_id
        ).where(J.tenant_id == self.tenant, J.user_id == self.user)
        runs = (
            select(
                E.execution_id,
                case((B.execution_id.is_not(None), "benchmark"), else_="execution"),
                E.problem_id,
                E.digest,
                cast(E.record["started_at"].astext, DateTime(timezone=True)),
                E.record["solver_id"].astext,
            )
            .outerjoin(
                B,
                and_(
                    B.tenant_id == E.tenant_id,
                    B.user_id == E.user_id,
                    B.execution_id == E.execution_id,
                ),
            )
            .where(
                E.tenant_id == self.tenant,
                E.user_id == self.user,
                ~select(J.job_id)
                .where(
                    J.tenant_id == E.tenant_id,
                    J.user_id == E.user_id,
                    J.execution_id == E.execution_id,
                )
                .exists(),
            )
        )
        history = union_all(decisions, jobs, runs).subquery()
        stmt = select(history)
        if key is not None:
            stmt = stmt.where(history.c.experiment_id == key)
        if problem_id is not None:
            stmt = stmt.where(history.c.problem_id == problem_id)
        if kind is not None:
            stmt = stmt.where(history.c.kind == kind)
        with self.repo.db.session() as session:
            rows = session.execute(
                stmt.order_by(history.c.created_at.desc(), history.c.experiment_id.desc())
                .limit(limit)
                .offset(offset)
            ).mappings()
            return [Summary.model_validate(dict(row)) for row in rows]

    def benchmarks(self) -> list[BenchmarkMetrics]:
        data = B.record
        keys = [data[k].astext.label(k) for k in ("solver_id", "solver_version", "backend_id")]
        stmt = (
            select(
                *keys,
                func.count().label("observations"),
                func.count().filter(data["verified"].as_boolean()).label("verified"),
                func.count().filter(data["status"].astext == "ERROR").label("errors"),
                func.count().filter(data["status"].astext == "TIMEOUT").label("timeouts"),
                func.avg(cast(data["runtime_seconds"].astext, Float)).label("mean_runtime_seconds"),
            )
            .where(B.tenant_id == self.tenant, B.user_id == self.user)
            .group_by(*keys)
            .order_by(*keys)
        )
        with self.repo.db.session() as session:
            return [
                BenchmarkMetrics.model_validate(dict(row))
                for row in session.execute(stmt).mappings()
            ]

    def routing(self) -> list[RoutingMetrics]:
        pick = D.record["selected"]
        keys = [D.record[k].astext.label(k) for k in ("strategy", "rules_version", "model_version")]
        solver = pick["solver_id"].astext.label("selected_solver")
        chosen = J.solver_id == solver
        matched = and_(
            chosen,
            J.status == "COMPLETED",
            E.record["solver_id"].astext == solver,
            E.record["backend_id"].astext == pick["backend_id"].astext,
            E.record["solver_version"].astext == pick["solver_version"].astext,
        )
        predicted = cast(pick["prediction"]["runtime_seconds"].astext, Float)
        error = func.abs(predicted - cast(E.record["elapsed_seconds"].astext, Float))
        stmt = (
            select(
                *keys,
                solver,
                func.count(func.distinct(D.decision_id)).label("decisions"),
                func.count(J.job_id).label("linked_jobs"),
                func.count().filter(chosen).label("selected_jobs"),
                func.count().filter(J.status == "COMPLETED").label("completed"),
                func.count().filter(J.status == "FAILED").label("failed"),
                func.count().filter(J.status == "CANCELLED").label("cancelled"),
                func.count().filter(J.status == "TIMEOUT").label("timed_out"),
                func.count(error).filter(matched).label("runtime_pairs"),
                func.avg(error).filter(matched).label("runtime_mae_seconds"),
            )
            .select_from(D)
            .outerjoin(
                J,
                and_(
                    J.tenant_id == D.tenant_id,
                    J.user_id == D.user_id,
                    J.decision_id == D.decision_id,
                ),
            )
            .outerjoin(
                E,
                and_(
                    E.tenant_id == J.tenant_id,
                    E.user_id == J.user_id,
                    E.execution_id == J.execution_id,
                ),
            )
            .where(D.tenant_id == self.tenant, D.user_id == self.user)
            .group_by(*keys, solver)
            .order_by(*keys, solver)
        )
        with self.repo.db.session() as session:
            return [
                RoutingMetrics.model_validate(dict(row), strict=False)
                for row in session.execute(stmt).mappings()
            ]
