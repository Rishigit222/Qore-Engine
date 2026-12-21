from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session
from starlette.responses import JSONResponse

from app.core.dependencies import get_session
from app.core.security import ERRORS, csrf, get_tenant_id
from app.repositories.problems import Problems
from app.schemas.documents import CreateDocument, StoredDocument
from app.schemas.features import Features, Placement
from app.services.problems import ProblemService
from qx.api.errors import error_response, request_id_from
from qx.api.schemas import ErrorEnvelope

router = APIRouter(
    prefix="/api/v1/problems",
    tags=["problems"],
    responses=ERRORS,
)


def service(
    session: Annotated[Session, Depends(get_session)],
    tenant_id: Annotated[UUID, Depends(get_tenant_id)],
) -> ProblemService:
    return ProblemService(Problems(session, tenant_id))


Injected = Annotated[ProblemService, Depends(service)]


async def missing(request: Request, exc: Exception) -> JSONResponse:
    return error_response(404, request_id_from(request))


@router.post("", status_code=201, dependencies=[Depends(csrf)])
def create(body: CreateDocument, problems: Injected) -> StoredDocument:
    return problems.create(body)


@router.get("/{problem_id}", responses={404: {"model": ErrorEnvelope}})
def get(problem_id: UUID, problems: Injected) -> StoredDocument:
    return problems.get(problem_id)


@router.get("")
def page(
    problems: Injected,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0, le=2147483647)] = 0,
) -> list[StoredDocument]:
    return problems.page(limit, offset)


@router.post(
    "/{problem_id}/features",
    dependencies=[Depends(csrf)],
    responses={404: {"model": ErrorEnvelope}},
)
def features(problem_id: UUID, problems: Injected, placement: Placement | None = None) -> Features:
    return problems.features(problem_id, placement)
