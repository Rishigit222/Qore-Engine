"""Decision provenance and explicit account-to-account training grants."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKeyConstraint, Index
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class DecisionRow(Base):
    __tablename__ = "qx_decisions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "user_id", "problem_id", "digest"],
            [f"qx_confirmations.{k}" for k in ("tenant_id", "user_id", "problem_id", "digest")],
            ondelete="CASCADE",
        ),
        Index("ix_decisions_owner_created", "tenant_id", "user_id", "created_at", "decision_id"),
    )
    tenant_id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(primary_key=True)
    decision_id: Mapped[UUID] = mapped_column(primary_key=True)
    problem_id: Mapped[UUID]
    digest: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    record: Mapped[dict[str, object]] = mapped_column(JSONB)
    options: Mapped[dict[str, object]] = mapped_column(JSONB)


class GrantRow(Base):
    __tablename__ = "qx_learning_grants"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "user_id"],
            ["qx_accounts.tenant_id", "qx_accounts.user_id"],
            ondelete="CASCADE",
        ),
    )
    tenant_id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(primary_key=True)
    recipient_tenant: Mapped[UUID] = mapped_column(primary_key=True)
    recipient_user: Mapped[UUID] = mapped_column(primary_key=True)
    grant_id: Mapped[UUID]
    granted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
