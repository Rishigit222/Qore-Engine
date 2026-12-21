"""Read-only discovery. No problem data, ranking or execution."""

from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.dependencies import Dependencies, get_dependencies
from app.core.security import current_user
from app.solvers.contracts import Entry
from qx.api.schemas import ErrorEnvelope

router = APIRouter(tags=["solvers"], dependencies=[Depends(current_user)])


@router.get(
    "/api/v1/solvers", responses={401: {"model": ErrorEnvelope}, 503: {"model": ErrorEnvelope}}
)
def list_solvers(deps: Annotated[Dependencies, Depends(get_dependencies)]) -> list[Entry]:
    """List actual implementations and explicitly unavailable planned IDs in stable ID order."""
    return deps.solvers.catalog()
