from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException

from app.compiler.confirmation import ConfirmationRequired
from app.core.dependencies import Dependencies, get_dependencies
from app.core.security import ERRORS, Current, csrf
from app.repositories.executions import Executions
from app.schemas.executions import ComputeRequest, Execution
from app.schemas.quantum import QuantumExecution
from app.services.classical import CapacityExceeded, compute
from app.solvers.classical import Unsupported
from app.solvers.registry import SolverUnavailable
from qx.api.schemas import ErrorEnvelope

router = APIRouter(
    prefix="/api/v1", tags=["classical"], responses={**ERRORS, 404: {"model": ErrorEnvelope}}
)
Deps = Annotated[Dependencies, Depends(get_dependencies)]


def repository(deps: Deps, user: Current) -> Executions:
    return Executions(deps.database, user.tenant_id, user.user_id)


Records = Annotated[Executions, Depends(repository)]


@router.post(
    "/compute/classical", dependencies=[Depends(csrf)], responses={409: {"model": ErrorEnvelope}}
)
def run(body: ComputeRequest, records: Records, deps: Deps) -> Execution:
    try:
        return compute(records, deps.solvers, body)
    except ConfirmationRequired:
        raise HTTPException(409) from None
    except Unsupported:
        raise HTTPException(422) from None
    except (CapacityExceeded, SolverUnavailable):
        raise HTTPException(503) from None


@router.get("/executions/{id}")
def get_execution(id: UUID, records: Records) -> QuantumExecution | Execution:
    result = records.get(id)
    if result is None:
        raise HTTPException(404)
    return result
