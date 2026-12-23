from datetime import datetime
from uuid import UUID

from sqlalchemy import BigInteger, DateTime, ForeignKeyConstraint, Index, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base
from app.schemas.jobs import State


class JobRow(Base):
    __tablename__ = "qx_jobs"
    __table_args__ = (
        UniqueConstraint("tenant_id", "user_id", "request_key"),
        ForeignKeyConstraint(
            ["tenant_id", "user_id", "decision_id"],
            ["qx_decisions.tenant_id", "qx_decisions.user_id", "qx_decisions.decision_id"],
            name="fk_jobs_decision",
        ),
        Index("ix_jobs_owner_decision", "tenant_id", "user_id", "decision_id"),
        Index("ix_jobs_owner_created", "tenant_id", "user_id", "created_at", "job_id"),
        ForeignKeyConstraint(
            ["tenant_id", "user_id", "problem_id", "digest"],
            [f"qx_confirmations.{k}" for k in ("tenant_id", "user_id", "problem_id", "digest")],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "user_id", "execution_id"],
            [f"qx_executions.{k}" for k in ("tenant_id", "user_id", "execution_id")],
            ondelete="CASCADE",
        ),
    )
    tenant_id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(primary_key=True)
    job_id: Mapped[UUID] = mapped_column(primary_key=True)
    decision_id: Mapped[UUID | None]
    problem_id: Mapped[UUID]
    digest: Mapped[str]
    request_key: Mapped[str]
    payload: Mapped[dict[str, object]] = mapped_column(JSONB)
    solver_id: Mapped[str]
    status: Mapped[State] = mapped_column(String())
    dispatched: Mapped[bool]
    reserved_microusd: Mapped[int] = mapped_column(BigInteger, server_default="0")
    attempts: Mapped[int]
    time_limit_seconds: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    execution_id: Mapped[UUID | None]
    reason: Mapped[str | None]
