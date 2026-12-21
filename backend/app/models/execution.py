from uuid import UUID

from sqlalchemy import ForeignKeyConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class ExecutionRow(Base):
    __tablename__ = "qx_executions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "user_id", "problem_id", "digest"],
            [
                "qx_confirmations.tenant_id",
                "qx_confirmations.user_id",
                "qx_confirmations.problem_id",
                "qx_confirmations.digest",
            ],
            ondelete="CASCADE",
        ),
    )
    tenant_id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(primary_key=True)
    execution_id: Mapped[UUID] = mapped_column(primary_key=True)
    problem_id: Mapped[UUID]
    digest: Mapped[str]
    record: Mapped[dict[str, object]] = mapped_column(JSONB)
