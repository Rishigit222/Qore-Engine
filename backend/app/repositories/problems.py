from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import ConfirmationRow, FeatureRow, ProblemRow
from app.schemas.documents import StoredDocument, stored_document
from app.schemas.features import Features, Placement


class Problems:
    def __init__(self, session: Session, tenant_id: UUID) -> None:
        self.session = session
        self.tenant_id = tenant_id

    def save(self, value: StoredDocument) -> None:
        with self.session.begin():
            self.session.add(
                ProblemRow(
                    id=value.problem_id,
                    tenant_id=self.tenant_id,
                    document=value.model_dump(mode="json", exclude={"problem_id"}),
                )
            )

    @staticmethod
    def decode(row: ProblemRow) -> StoredDocument:
        return stored_document.validate_python({**row.document, "problem_id": row.id})

    def get(self, key: UUID) -> StoredDocument | None:
        row = self.session.scalar(
            select(ProblemRow).where(ProblemRow.tenant_id == self.tenant_id, ProblemRow.id == key)
        )
        return self.decode(row) if row else None

    def page(self, limit: int, offset: int) -> list[StoredDocument]:
        query = (
            select(ProblemRow)
            .where(ProblemRow.tenant_id == self.tenant_id)
            .order_by(ProblemRow.id)
            .limit(limit)
            .offset(offset)
        )
        return [self.decode(row) for row in self.session.scalars(query)]

    def store_features(self, vector: Features, placement: Placement | None) -> None:
        statement = (
            insert(FeatureRow)
            .values(
                problem_id=vector.problem_id,
                tenant_id=self.tenant_id,
                schema_version=vector.schema_version,
                input_digest=vector.input_digest,
                placement=placement.model_dump(mode="json") if placement else None,
                vector=vector.model_dump(mode="json"),
            )
            .on_conflict_do_nothing()
        )
        self.session.execute(statement)
        self.session.commit()

    def confirmed_at(self, user_id: UUID, problem_id: UUID, digest: str) -> datetime | None:
        return self.session.scalar(
            select(ConfirmationRow.confirmed_at).where(
                ConfirmationRow.tenant_id == self.tenant_id,
                ConfirmationRow.user_id == user_id,
                ConfirmationRow.problem_id == problem_id,
                ConfirmationRow.digest == digest,
            )
        )

    def record_confirmation(self, user_id: UUID, problem_id: UUID, digest: str) -> datetime:
        self.session.execute(
            insert(ConfirmationRow)
            .values(tenant_id=self.tenant_id, user_id=user_id, problem_id=problem_id, digest=digest)
            .on_conflict_do_nothing()
        )
        timestamp = self.confirmed_at(user_id, problem_id, digest)
        if timestamp is None:
            raise RuntimeError("Missing confirmation after insert")
        self.session.commit()
        return timestamp
