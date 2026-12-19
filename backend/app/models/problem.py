from uuid import UUID

from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class ProblemRow(Base):
    __tablename__ = "qx_problems"
    id: Mapped[UUID] = mapped_column(primary_key=True)
    document: Mapped[dict[str, object]] = mapped_column(JSONB)
