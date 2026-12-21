from fastapi import APIRouter, Depends, HTTPException

from app.api.classical import Records
from app.compiler.confirmation import ConfirmationRequired
from app.core.security import ERRORS, csrf
from app.quantum.maxcut import InvalidGraph
from app.schemas.evaluations import Evaluation, EvaluationRequest
from app.services.evaluations import SnapshotMismatch, evaluate
from app.solvers.classical import Unsupported
from qx.api.schemas import ErrorEnvelope

router = APIRouter(
    prefix="/api/v1",
    tags=["evaluations"],
    responses={**ERRORS, 404: {"model": ErrorEnvelope}, 409: {"model": ErrorEnvelope}},
)


@router.post("/evaluations", dependencies=[Depends(csrf)])
def assess(body: EvaluationRequest, records: Records) -> Evaluation:
    """Independently check and compare submitted or stored candidates."""
    try:
        return evaluate(records, body)
    except (ConfirmationRequired, SnapshotMismatch):
        raise HTTPException(409) from None
    except (InvalidGraph, Unsupported):
        raise HTTPException(422) from None
    except TimeoutError:
        raise HTTPException(503) from None
