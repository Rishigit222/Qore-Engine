from fastapi import APIRouter, Depends, HTTPException

from app.api.classical import Deps, Records
from app.compiler.confirmation import ConfirmationRequired
from app.core.security import ERRORS, csrf
from app.schemas.routing import Decision, RouteRequest
from app.services.routing import decide
from qx.api.schemas import ErrorEnvelope

router = APIRouter(
    prefix="/api/v1/router",
    tags=["routing"],
    responses={**ERRORS, 404: {"model": ErrorEnvelope}, 409: {"model": ErrorEnvelope}},
)


@router.post("/decide", dependencies=[Depends(csrf)])
def recommend(body: RouteRequest, records: Records, deps: Deps) -> Decision:
    """Recommend compatible solvers for a reviewed problem without executing it."""
    try:
        return decide(records, deps.solvers, body)
    except ConfirmationRequired:
        raise HTTPException(409) from None
