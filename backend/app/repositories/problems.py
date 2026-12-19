from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ProblemRow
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
