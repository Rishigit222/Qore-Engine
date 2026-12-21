from uuid import UUID

from sqlalchemy import ForeignKeyConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class FeatureRow(Base):
    __tablename__ = "qx_features"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "problem_id"],
            ["qx_problems.tenant_id", "qx_problems.id"],
            ondelete="CASCADE",
        ),
    )
    tenant_id: Mapped[UUID] = mapped_column(nullable=False)
    problem_id: Mapped[UUID] = mapped_column(primary_key=True)
    schema_version: Mapped[str] = mapped_column(primary_key=True)
    input_digest: Mapped[str] = mapped_column(primary_key=True)
    placement: Mapped[dict[str, object] | None] = mapped_column(JSONB(none_as_null=True))
    vector: Mapped[dict[str, object]] = mapped_column(JSONB)
