"""Stateless compilation boundary."""

from typing import Annotated, cast

from fastapi import APIRouter, Depends, HTTPException, Request

from app.compiler.contracts import (
    BadOutput,
    Clarification,
    InvalidRequest,
    Provider,
    ProviderFailure,
    RequestText,
    Result,
)
from app.compiler.service import compile_request
from app.core.security import ERRORS, csrf
from app.schemas.documents import CreateDocument
from qx.api.schemas import ErrorEnvelope

router = APIRouter(
    prefix="/api/v1/compiler",
    tags=["compiler"],
    dependencies=[Depends(csrf)],
    responses={**ERRORS, 502: {"model": ErrorEnvelope}},
)


def provider(request: Request) -> Provider:
    return cast(Provider, request.app.state.compiler_provider)


Model = Annotated[Provider, Depends(provider)]


def respond(body: RequestText, model: Provider) -> Result:
    try:
        return compile_request(model, body)
    except InvalidRequest:
        raise HTTPException(422) from None
    except BadOutput:
        raise HTTPException(502) from None
    except ProviderFailure:
        raise HTTPException(503) from None


@router.post("/parse")
def parse(body: RequestText, model: Model) -> Result:
    return respond(body, model)


@router.post("/clarify")
def clarify(body: Clarification, model: Model) -> Result:
    return respond(body, model)


@router.post("/validate", responses={422: {"model": ErrorEnvelope}})
def validate(body: CreateDocument) -> CreateDocument:
    return body
