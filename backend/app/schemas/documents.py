"""Version-discriminated QX-IR request and storage boundaries."""

from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, TypeAdapter

from app.schemas.features import Placement
from app.schemas.problems import Optimization, ProblemCreate, ProblemFields, QXProblem, Satisfaction


class CloudCreate(ProblemFields):
    schema_version: Literal["1.1.0"]
    problem: Optimization | Satisfaction = Field(discriminator="kind")
    placement: Placement


class CloudProblem(CloudCreate):
    problem_id: UUID


CreateDocument = Annotated[ProblemCreate | CloudCreate, Field(discriminator="schema_version")]
StoredDocument = Annotated[QXProblem | CloudProblem, Field(discriminator="schema_version")]
stored_document = TypeAdapter(StoredDocument)
