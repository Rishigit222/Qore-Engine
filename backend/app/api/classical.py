from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException

from app.core.dependencies import Dependencies, get_dependencies
from app.core.security import ERRORS, Current
from app.repositories.executions import Executions
from app.schemas.executions import Execution
from app.schemas.quantum import QuantumExecution
from qx.api.schemas import ErrorEnvelope

router = APIRouter(
    prefix="/api/v1", tags=["classical"], responses={**ERRORS, 404: {"model": ErrorEnvelope}}
)
Deps = Annotated[Dependencies, Depends(get_dependencies)]


def repository(deps: Deps, user: Current) -> Executions:
    return Executions(deps.database, user.tenant_id, user.user_id)


Records = Annotated[Executions, Depends(repository)]


@router.get("/executions/{id}")
def get_execution(id: UUID, records: Records) -> QuantumExecution | Execution:
    result = records.get(id)
    if result is None:
        raise HTTPException(404)
    return result
