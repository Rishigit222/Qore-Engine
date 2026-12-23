"""Compile drafts and confirm saved documents without executing them."""

from typing import Annotated, cast

from fastapi import APIRouter, Depends, HTTPException, Request

from app.api.problems import Injected
from app.compiler.confirmation import ConfirmationRequired, Receipt, Review, confirm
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
from app.core.security import ERRORS, Current, csrf
from app.schemas.documents import CreateDocument
from qx.api.schemas import ErrorEnvelope

router = APIRouter(
    prefix="/api/v1/compiler",
    tags=["compiler"],
    dependencies=[Depends(csrf)],
    responses=ERRORS,
)


def provider(request: Request, user: Current) -> Provider:
    controls = request.app.state.dependencies.controls
    if controls.config.ai_provider == "bedrock":
        controls.meter_model(user.tenant_id, user.user_id)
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


@router.post("/parse", responses={502: {"model": ErrorEnvelope}})
def parse(body: RequestText, model: Model) -> Result:
    return respond(body, model)


@router.post("/clarify", responses={502: {"model": ErrorEnvelope}})
def clarify(body: Clarification, model: Model) -> Result:
    return respond(body, model)


@router.post("/validate", responses={422: {"model": ErrorEnvelope}})
def validate(body: CreateDocument) -> CreateDocument:
    return body


@router.post("/confirm", responses={404: {"model": ErrorEnvelope}, 409: {"model": ErrorEnvelope}})
def confirm_review(body: Review, user: Current, problems: Injected) -> Receipt:
    try:
        return confirm(problems, user.user_id, body)
    except ConfirmationRequired:
        raise HTTPException(409) from None
