from fastapi import APIRouter

from app.api.classical import Deps
from app.core.security import ERRORS, Current
from app.schemas.quantum import Device
from app.solvers.quantum import devices
from qx.api.schemas import ErrorEnvelope

router = APIRouter(
    prefix="/api/v1", tags=["quantum"], responses={**ERRORS, 503: {"model": ErrorEnvelope}}
)


@router.get("/quantum/devices")
def discover(deps: Deps, user: Current) -> list[Device]:
    return devices(deps.solvers)
