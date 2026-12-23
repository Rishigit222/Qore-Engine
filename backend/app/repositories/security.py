"""PostgreSQL fixed-window limits shared by all replicas."""

from datetime import UTC, datetime
from hashlib import sha256
from uuid import UUID, uuid4

from sqlalchemy import BigInteger, Float, case, cast, func, literal, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.config import BackendSettings
from app.database.connection import Database
from app.models.execution import ExecutionRow
from app.models.security import Audit, Counter
from app.schemas.security import Event, Usage


class Limited(Exception):
    """Quota exhausted."""


def day() -> datetime:
    return datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)


def event(
    db: Session, tenant: UUID, user: UUID | None, action: str, outcome: str, ref: UUID | None = None
) -> None:
    db.add(
        Audit(
            tenant_id=tenant,
            user_id=user,
            event_id=uuid4(),
            occurred_at=datetime.now(UTC),
            action=action,
            outcome=outcome,
            reference=ref,
        )
    )


def debit(
    db: Session, tenant: UUID, metric: str, amount: int = 1, limit: int = 2**62, subject: str = ""
) -> bool:
    if not 0 < amount <= limit:
        return False
    start = datetime.now(UTC).replace(second=0, microsecond=0) if subject else day()
    stmt = insert(Counter).values(
        tenant_id=tenant, metric=metric, subject=subject, window=start, amount=amount
    )
    value = case(
        (Counter.window < start, stmt.excluded.amount), else_=Counter.amount + stmt.excluded.amount
    )
    return (
        db.scalar(
            stmt.on_conflict_do_update(
                index_elements=["tenant_id", "metric", "subject"],
                set_={"window": start, "amount": value},
                where=(Counter.window <= start) & (value <= literal(limit, BigInteger())),
            ).returning(Counter.amount)
        )
        is not None
    )


def reserve(db: Session, tenant: UUID, amount: int, cap: int) -> None:
    if not debit(db, tenant, "reserved_microusd", amount, cap):
        raise Limited


class Controls:
    def __init__(self, db: Database, config: BackendSettings):
        self.db = db
        self.config = config
        self.cap = config.daily_cap_microusd or config.braket_cap_microusd

    def login(self, tenant: UUID, name: str) -> None:
        limit = self.config.login_per_minute
        with self.db.session() as db, db.begin():
            allowed = debit(db, tenant, "login", 1, limit * 10, "tenant") and debit(
                db, tenant, "login", 1, limit, sha256(name.encode()).hexdigest()
            )
        if not allowed:
            raise Limited

    def authorize(
        self, tenant: UUID, user: UUID, route: str, method: str, allowed: bool, ref: UUID
    ) -> None:
        with self.db.session() as db, db.begin():
            if not debit(db, tenant, "api", 1, self.config.requests_per_minute, str(user)):
                raise Limited
            debit(db, tenant, "requests")
            if method != "GET" or not allowed or "/admin/" in route:
                event(
                    db,
                    tenant,
                    user,
                    method + " " + route,
                    "authorized" if allowed else "denied",
                    ref,
                )

    def meter_model(self, tenant: UUID, user: UUID) -> None:
        with self.db.session() as db, db.begin():
            reserve(db, tenant, self.config.bedrock_request_microusd, self.cap)
            event(db, tenant, user, "bedrock", "reserved")

    def events(self, tenant: UUID, limit: int) -> list[Event]:
        with self.db.session() as db:
            rows = db.scalars(
                select(Audit)
                .where(Audit.tenant_id == tenant)
                .order_by(Audit.occurred_at.desc(), Audit.event_id.desc())
                .limit(limit)
            )
            return [Event.model_validate(row, from_attributes=True) for row in rows]

    def usage(self, tenant: UUID) -> Usage:
        start = day()
        with self.db.session() as db:
            values = {
                r.metric: r.amount
                for r in db.scalars(
                    select(Counter).where(
                        Counter.tenant_id == tenant, Counter.subject == "", Counter.window == start
                    )
                )
            }
            data = ExecutionRow.record
            count, elapsed = db.execute(
                select(func.count(), func.sum(cast(data["elapsed_seconds"].astext, Float))).where(
                    ExecutionRow.tenant_id == tenant,
                    cast(data["started_at"].astext, Audit.occurred_at.type) >= start,
                )
            ).one()
        return Usage(
            day_utc=start,
            requests=values.get("requests", 0),
            jobs=values.get("jobs", 0),
            executions=count,
            execution_seconds=elapsed or 0.0,
            reserved_microusd=values.get("reserved_microusd", 0),
            daily_cap_microusd=self.cap,
        )
