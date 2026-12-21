from fastapi import APIRouter, Depends, HTTPException

from app.api.classical import Deps, Records
from app.compiler.confirmation import ConfirmationRequired
from app.core.security import ERRORS, Current, csrf
from app.quantum.maxcut import InvalidGraph
from app.schemas.quantum import Device, QuantumExecution, QuantumRequest
from app.services.quantum import compute
from app.solvers.quantum import devices
from app.solvers.registry import SolverUnavailable
from qx.api.schemas import ErrorEnvelope

router = APIRouter(
    prefix="/api/v1", tags=["quantum"], responses={**ERRORS, 503: {"model": ErrorEnvelope}}
)


@router.get("/quantum/devices")
def discover(deps: Deps, user: Current) -> list[Device]:
    return devices(deps.solvers)


@router.post(
    "/compute/quantum",
    dependencies=[Depends(csrf)],
    responses={404: {"model": ErrorEnvelope}, 409: {"model": ErrorEnvelope}},
)
def run(body: QuantumRequest, records: Records, deps: Deps) -> QuantumExecution:
    try:
        return compute(records, deps.solvers, body)
    except ConfirmationRequired:
        raise HTTPException(409) from None
    except InvalidGraph:
        raise HTTPException(422) from None
    except PermissionError:
        raise HTTPException(403) from None
    except SolverUnavailable:
        raise HTTPException(503) from None
