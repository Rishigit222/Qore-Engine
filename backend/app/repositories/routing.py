from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select

from app.models.routing import BenchmarkRow, RouterModelRow
from app.repositories.executions import Executions
from app.schemas.routing import Artifact, Observation


class Evidence:
    def __init__(self, repo: Executions):
        self.repo = repo

    def record(self, key: UUID, observation: Observation) -> None:
        r = self.repo
        with r.db.session() as session, session.begin():
            session.add(
                BenchmarkRow(
                    tenant_id=r.tenant_id,
                    user_id=r.user_id,
                    execution_id=key,
                    created_at=datetime.now(UTC),
                    record=observation.model_dump(mode="json"),
                )
            )

    def observations(self) -> list[Observation]:
        r = self.repo
        with r.db.session() as session:
            rows = session.scalars(
                select(BenchmarkRow.record)
                .where(BenchmarkRow.tenant_id == r.tenant_id, BenchmarkRow.user_id == r.user_id)
                .order_by(BenchmarkRow.created_at.desc())
                .limit(2000)
            )
            return [Observation.model_validate(row, strict=False) for row in rows]

    def save(self, model: Artifact) -> None:
        r = self.repo
        with r.db.session() as session, session.begin():
            session.add(
                RouterModelRow(
                    tenant_id=r.tenant_id,
                    user_id=r.user_id,
                    version=model.version,
                    created_at=datetime.now(UTC),
                    artifact=model.model_dump(mode="json"),
                )
            )

    def latest(self) -> Artifact | None:
        r = self.repo
        with r.db.session() as session:
            value = session.scalar(
                select(RouterModelRow.artifact)
                .where(RouterModelRow.tenant_id == r.tenant_id, RouterModelRow.user_id == r.user_id)
                .order_by(RouterModelRow.created_at.desc())
                .limit(1)
            )
            return Artifact.model_validate(value, strict=False) if value else None
