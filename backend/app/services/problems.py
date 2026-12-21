from uuid import UUID, uuid4

from app.repositories.problems import Problems
from app.schemas.features import Features, Placement
from app.schemas.problems import ProblemCreate, QXProblem
from app.services.features import extract


class MissingProblem(Exception):
    """No problem exists for this ID."""


class ProblemService:
    def __init__(self, repository: Problems) -> None:
        self.repo = repository

    def create(self, request: ProblemCreate) -> QXProblem:
        value = QXProblem.model_validate({**request.model_dump(), "problem_id": uuid4()})
        self.repo.save(value)
        return value

    def get(self, key: UUID) -> QXProblem:
        value = self.repo.get(key)
        if value is None:
            raise MissingProblem()
        return value

    def page(self, limit: int, offset: int) -> list[QXProblem]:
        return self.repo.page(limit, offset)

    def features(self, key: UUID, placement: Placement | None) -> Features:
        vector = extract(self.get(key), placement)
        self.repo.store_features(vector, placement)
        return vector
