from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response

from app.api.classical import Deps, Records
from app.compiler.confirmation import ConfirmationRequired
from app.core.security import ERRORS, csrf
from app.quantum.maxcut import InvalidGraph
from app.repositories.jobs import Conflict, Jobs, NotFound
from app.schemas.executions import ComputeRequest
from app.schemas.jobs import Job, NewJob, Submission
from app.schemas.quantum import QuantumRequest
from app.services.jobs import DispatchError, submit
from app.solvers.classical import Unsupported
from app.solvers.registry import SolverUnavailable
from qx.api.schemas import ErrorEnvelope

router = APIRouter(
    prefix="/api/v1",
    tags=["jobs"],
    responses={**ERRORS, 404: {"model": ErrorEnvelope}, 409: {"model": ErrorEnvelope}},
)
Key = Annotated[
    str | None,
    Header(
        alias="Idempotency-Key",
        pattern=r"^[a-zA-Z0-9._:-]{1,128}$",
        description="Required for paid jobs. Reuse only for the same request.",
    ),
]


def accept(body: Submission, repo: Records, deps: Deps, response: Response, key: Key) -> Job:
    try:
        job = submit(repo, deps, body, key)
    except NotFound:
        raise HTTPException(404) from None
    except (ConfirmationRequired, Conflict):
        raise HTTPException(409) from None
    except (InvalidGraph, Unsupported):
        raise HTTPException(422) from None
    except PermissionError:
        raise HTTPException(403) from None
    except (SolverUnavailable, DispatchError):
        raise HTTPException(503) from None
    response.headers["Location"] = f"/api/v1/jobs/{job.job_id}"
    return job


@router.post("/jobs", status_code=202, dependencies=[Depends(csrf)])
def create(body: NewJob, repo: Records, deps: Deps, response: Response, key: Key = None) -> Job:
    return accept(body, repo, deps, response, key)


@router.post("/compute/classical", status_code=202, dependencies=[Depends(csrf)])
def enqueue_classical(
    body: ComputeRequest, repo: Records, deps: Deps, response: Response, key: Key = None
) -> Job:
    return accept(body, repo, deps, response, key)


@router.post("/compute/quantum", status_code=202, dependencies=[Depends(csrf)])
def enqueue_quantum(
    body: QuantumRequest, repo: Records, deps: Deps, response: Response, key: Key = None
) -> Job:
    return accept(body, repo, deps, response, key)


@router.get("/jobs")
def recent(
    repo: Records,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[Job]:
    return Jobs(repo).recent(limit, offset)


@router.get("/jobs/{id}")
def status(id: UUID, repo: Records) -> Job:
    try:
        return Jobs(repo).get(id)
    except NotFound:
        raise HTTPException(404) from None


@router.post("/jobs/{id}/cancel", dependencies=[Depends(csrf)])
def cancel(id: UUID, repo: Records) -> Job:
    try:
        return Jobs(repo).cancel(id)
    except NotFound:
        raise HTTPException(404) from None
    except Conflict:
        raise HTTPException(409) from None
