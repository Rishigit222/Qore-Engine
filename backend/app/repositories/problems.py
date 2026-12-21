from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import FeatureRow, ProblemRow
from app.schemas.features import Features, Placement
from app.schemas.problems import QXProblem


class Problems:
    def __init__(self, session: Session) -> None:
        self.session = session

    def save(self, value: QXProblem) -> None:
        with self.session.begin():
            self.session.add(
                ProblemRow(
                    id=value.problem_id,
                    document=value.model_dump(mode="json", exclude={"problem_id"}),
                )
            )

    @staticmethod
    def decode(row: ProblemRow) -> QXProblem:
        return QXProblem.model_validate({**row.document, "problem_id": row.id})

    def get(self, key: UUID) -> QXProblem | None:
        row = self.session.get(ProblemRow, key)
        return self.decode(row) if row else None

    def page(self, limit: int, offset: int) -> list[QXProblem]:
        query = select(ProblemRow).order_by(ProblemRow.id).limit(limit).offset(offset)
        return [self.decode(row) for row in self.session.scalars(query)]

    def store_features(self, vector: Features, placement: Placement | None) -> None:
        statement = (
            insert(FeatureRow)
            .values(
                problem_id=vector.problem_id,
                schema_version=vector.schema_version,
                input_digest=vector.input_digest,
                placement=placement.model_dump(mode="json") if placement else None,
                vector=vector.model_dump(mode="json"),
            )
            .on_conflict_do_nothing()
        )
        self.session.execute(statement)
        self.session.commit()
