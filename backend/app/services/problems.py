from uuid import UUID, uuid4

from app.repositories.problems import Problems
from app.schemas.documents import CreateDocument, StoredDocument, stored_document
from app.schemas.features import Features, Placement
from app.services.features import effective_placement, extract


class MissingProblem(Exception):
    """No problem exists for this ID."""


class ProblemService:
    def __init__(self, repository: Problems) -> None:
        self.repo = repository

    def create(self, request: CreateDocument) -> StoredDocument:
        value = stored_document.validate_python({**request.model_dump(), "problem_id": uuid4()})
        self.repo.save(value)
        return value

    def get(self, key: UUID) -> StoredDocument:
        value = self.repo.get(key)
        if value is None:
            raise MissingProblem()
        return value

    def page(self, limit: int, offset: int) -> list[StoredDocument]:
        return self.repo.page(limit, offset)

    def features(self, key: UUID, placement: Placement | None) -> Features:
        problem = self.get(key)
        placement = effective_placement(problem, placement)
        vector = extract(problem, placement)
        self.repo.store_features(vector, placement)
        return vector
