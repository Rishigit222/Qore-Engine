from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert

from app.models.experiments import GrantRow
from app.models.routing import BenchmarkRow, RouterModelRow
from app.repositories.executions import Executions
from app.schemas.routing import Artifact, Observation, TrainingGrant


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
                    artifact=model.model_dump(mode="json", exclude_none=True),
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
            if value is None:
                return None
            model = Artifact.model_validate(value, strict=False)
            if model.grant:
                grant = model.grant
                row = session.get(
                    GrantRow, (grant.tenant_id, grant.user_id, r.tenant_id, r.user_id)
                )
                if row is None or row.revoked_at is not None or row.grant_id != grant.grant_id:
                    return None
            return model

    def consent(self, tenant: UUID, user: UUID, *, allow: bool) -> None:
        r = self.repo
        if tenant == r.tenant_id:
            raise PermissionError
        scope = {
            "tenant_id": r.tenant_id,
            "user_id": r.user_id,
            "recipient_tenant": tenant,
            "recipient_user": user,
        }
        with r.db.session() as session, session.begin():
            now = datetime.now(UTC)
            if allow:
                values = {"grant_id": uuid4(), "granted_at": now, "revoked_at": None}
                session.execute(
                    insert(GrantRow)
                    .values(**scope, **values)
                    .on_conflict_do_update(
                        index_elements=list(scope),
                        set_=values,
                        where=GrantRow.revoked_at.is_not(None),
                    )
                )
            else:
                session.execute(
                    update(GrantRow)
                    .filter_by(**scope)
                    .where(GrantRow.revoked_at.is_(None))
                    .values(revoked_at=now)
                )

    @contextmanager
    def shared_training(
        self, tenant: UUID, user: UUID
    ) -> Iterator[tuple[TrainingGrant, list[Observation]]]:
        """Hold the source grant through training so revocation serializes with its use."""
        r = self.repo
        with r.db.session() as session, session.begin():
            grant = session.get(
                GrantRow, (tenant, user, r.tenant_id, r.user_id), with_for_update={"read": True}
            )
            if tenant == r.tenant_id or grant is None or grant.revoked_at is not None:
                raise PermissionError
            rows = session.scalars(
                select(BenchmarkRow.record)
                .where(BenchmarkRow.tenant_id == tenant, BenchmarkRow.user_id == user)
                .order_by(BenchmarkRow.created_at.desc())
                .limit(2000)
            )
            source = TrainingGrant(tenant_id=tenant, user_id=user, grant_id=grant.grant_id)
            yield source, [Observation.model_validate(row, strict=False) for row in rows]
