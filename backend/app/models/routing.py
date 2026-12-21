from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKeyConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class BenchmarkRow(Base):
    __tablename__ = "qx_benchmarks"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "user_id", "execution_id"],
            ["qx_executions.tenant_id", "qx_executions.user_id", "qx_executions.execution_id"],
            ondelete="CASCADE",
        ),
    )
    tenant_id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(primary_key=True)
    execution_id: Mapped[UUID] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    record: Mapped[dict[str, object]] = mapped_column(JSONB)


class RouterModelRow(Base):
    __tablename__ = "qx_router_models"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "user_id"],
            ["qx_accounts.tenant_id", "qx_accounts.user_id"],
            ondelete="CASCADE",
        ),
    )
    tenant_id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(primary_key=True)
    version: Mapped[UUID] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    artifact: Mapped[dict[str, object]] = mapped_column(JSONB)
