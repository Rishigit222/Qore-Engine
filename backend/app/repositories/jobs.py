"""Row locks serialize claims, cancellation and result publication."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.auth import Account
from app.models.execution import ExecutionRow
from app.models.job import JobRow
from app.repositories.executions import Executions
from app.repositories.security import day, debit, event, reserve
from app.schemas.executions import Execution
from app.schemas.jobs import Job, State, Submission


class Conflict(Exception):
    """Key reuse with different inputs or invalid transition."""


class NotFound(Exception):
    """No such job in the authenticated account."""


def now() -> datetime:
    return datetime.now(UTC)


def terminal(row: JobRow, state: State, reason: str | None = None) -> None:
    row.status = state
    row.finished_at = now()
    row.reason = reason


def expire(row: JobRow) -> None:
    if row.status == "QUEUED" and now() >= row.created_at + timedelta(hours=1):
        terminal(row, "TIMEOUT", "queue_deadline")
    if (
        row.status == "RUNNING"
        and row.started_at
        and now() >= row.started_at + timedelta(seconds=row.time_limit_seconds + 10)
    ):
        terminal(row, "TIMEOUT", "worker_deadline")


def view(row: JobRow) -> Job:
    return Job.model_validate(row, from_attributes=True)


class Jobs:
    def __init__(self, repo: Executions) -> None:
        self.repo = repo
        self.scope = (JobRow.tenant_id == repo.tenant_id, JobRow.user_id == repo.user_id)

    def lock(self, session: Session, key: UUID) -> JobRow:
        row = session.scalar(
            select(JobRow).where(*self.scope, JobRow.job_id == key).with_for_update()
        )
        if row is None:
            raise NotFound
        expire(row)
        return row

    def create(
        self,
        body: Submission,
        request_key: str,
        digest: str,
        limit: int,
        *,
        cost: int = 0,
        cap: int = 0,
    ) -> Job:
        payload = body.model_dump(mode="json", exclude={"decision_id"})
        with self.repo.db.session() as session, session.begin():
            created = session.scalar(
                insert(JobRow)
                .values(
                    tenant_id=self.repo.tenant_id,
                    user_id=self.repo.user_id,
                    job_id=uuid4(),
                    decision_id=body.decision_id,
                    problem_id=body.problem_id,
                    digest=digest,
                    request_key=request_key,
                    payload=payload,
                    solver_id=body.solver_id,
                    status="QUEUED",
                    reserved_microusd=cost,
                    attempts=0,
                    dispatched=False,
                    time_limit_seconds=limit,
                    created_at=now(),
                )
                .on_conflict_do_nothing(index_elements=["tenant_id", "user_id", "request_key"])
                .returning(JobRow.job_id)
            )
            if created:
                if cost:
                    reserve(session, self.repo.tenant_id, cost, cap)
                debit(session, self.repo.tenant_id, "jobs")
                event(session, self.repo.tenant_id, self.repo.user_id, "job", "queued", created)
            row = session.scalars(
                select(JobRow)
                .where(*self.scope, JobRow.request_key == request_key)
                .with_for_update()
            ).one()
            if (
                row.payload != payload
                or row.digest != digest
                or row.decision_id != body.decision_id
            ):
                raise Conflict
            expire(row)
            return view(row)

    def dispatch(self, key: UUID, publish: Callable[[], None]) -> Job:
        # The durable identity is already committed. Serialize concurrent publishers.
        with self.repo.db.session() as session, session.begin():
            row = self.lock(session, key)
            if row.status == "QUEUED" and not row.dispatched:
                publish()
                row.dispatched = True
            return view(row)

    def get(self, key: UUID) -> Job:
        with self.repo.db.session() as session, session.begin():
            return view(self.lock(session, key))

    def recent(self, limit: int, offset: int) -> list[Job]:
        with self.repo.db.session() as session, session.begin():
            rows = session.scalars(
                select(JobRow)
                .where(*self.scope)
                .order_by(JobRow.created_at.desc(), JobRow.job_id.desc())
                .offset(offset)
                .limit(limit)
                .with_for_update()
            ).all()
            for row in rows:
                expire(row)
            return [view(row) for row in rows]

    def cancel(self, key: UUID) -> Job:
        with self.repo.db.session() as session, session.begin():
            row = self.lock(session, key)
            if row.status == "QUEUED" or (row.status == "RUNNING" and row.solver_id != "braket"):
                terminal(row, "CANCELLED", "user_cancelled")
                event(session, row.tenant_id, row.user_id, "job", "cancelled", key)
            elif row.status != "CANCELLED":
                raise Conflict
            return view(row)

    def claim(self, key: UUID) -> JobRow | None:
        with self.repo.db.session() as session, session.begin():
            row = self.lock(session, key)
            if row.status != "QUEUED":
                return None
            actor = session.execute(
                select(Account.role, Account.active).where(
                    Account.tenant_id == row.tenant_id, Account.user_id == row.user_id
                )
            ).one_or_none()
            if (
                not actor
                or not actor.active
                or actor.role == "viewer"
                or (
                    row.solver_id == "braket"
                    and (
                        actor.role != "admin" or row.created_at < day() or not row.reserved_microusd
                    )
                )
            ):
                terminal(row, "FAILED", "authorization_expired")
                event(session, row.tenant_id, row.user_id, "job", "denied", key)
                return None
            row.status = "RUNNING"
            row.started_at = now()
            row.attempts += 1
            return row

    def retry_capacity(self, key: UUID) -> bool:
        with self.repo.db.session() as session, session.begin():
            row = self.lock(session, key)
            if row.status != "RUNNING":
                return False
            if row.attempts >= 3 or row.solver_id == "braket":
                terminal(row, "FAILED", "capacity_exhausted")
                return False
            row.status = "QUEUED"
            row.started_at = None
            return True

    def finish(self, key: UUID, result: Execution | None) -> None:
        with self.repo.db.session() as session, session.begin():
            row = self.lock(session, key)
            if row.status != "RUNNING":
                return
            if (
                result is None
                or result.problem_digest != row.digest
                or result.solver_id != row.solver_id
                or result.problem_id != row.problem_id
            ):
                terminal(row, "FAILED", "worker_failure")
                return
            session.add(
                ExecutionRow(
                    tenant_id=self.repo.tenant_id,
                    user_id=self.repo.user_id,
                    execution_id=result.execution_id,
                    problem_id=row.problem_id,
                    digest=row.digest,
                    record=result.model_dump(mode="json"),
                )
            )
            session.flush()
            row.execution_id = result.execution_id
            if result.result.status == "TIMEOUT" or result.elapsed_seconds > row.time_limit_seconds:
                terminal(row, "TIMEOUT", "solver_deadline")
            elif result.result.status == "ERROR":
                terminal(row, "FAILED", result.result.reason)
            else:
                terminal(row, "COMPLETED")
