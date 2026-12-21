"""Confirmation never executes a problem. Execution must load the approved snapshot."""

import json
from datetime import datetime
from hashlib import sha256
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, field_validator

from app.schemas.documents import CreateDocument, StoredDocument
from app.schemas.problems import IR
from app.services.problems import ProblemService


class Review(BaseModel):
    model_config = ConfigDict(extra="forbid")
    problem_id: UUID
    reviewed_problem: CreateDocument
    confirmed: Literal[True]

    @field_validator("confirmed", mode="before")
    @classmethod
    def explicit(cls, value: object) -> object:
        if value is not True:
            raise ValueError("Explicit confirmation required")
        return value


class Receipt(IR):
    problem_id: UUID
    user_id: UUID
    digest: str
    confirmed_at: datetime


class ConfirmationRequired(Exception):
    """The current document has not been approved by this account."""


def fingerprint(value: CreateDocument | StoredDocument) -> str:
    content = value.model_dump(mode="json", exclude={"problem_id"})
    return sha256(json.dumps(content, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def confirm(service: ProblemService, user_id: UUID, review: Review) -> Receipt:
    problem = service.get(review.problem_id)
    digest = fingerprint(problem)
    if digest != fingerprint(review.reviewed_problem):
        raise ConfirmationRequired
    timestamp = service.repo.record_confirmation(user_id, problem.problem_id, digest)
    return Receipt(
        user_id=user_id, problem_id=problem.problem_id, digest=digest, confirmed_at=timestamp
    )


def require_confirmed(service: ProblemService, user_id: UUID, problem_id: UUID) -> StoredDocument:
    """Future consumers must use this returned document, never an unchecked request body."""
    problem = service.get(problem_id)
    if service.repo.confirmed_at(user_id, problem_id, fingerprint(problem)) is None:
        raise ConfirmationRequired
    return problem
