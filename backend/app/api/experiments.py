from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query

from app.api.classical import Records
from app.core.security import ERRORS
from app.repositories.experiments import Memory
from app.repositories.jobs import NotFound
from app.schemas.experiments import BenchmarkMetrics, Experiment, Kind, RoutingMetrics, Summary
from app.services.experiments import detail
from qx.api.schemas import ErrorEnvelope

router = APIRouter(prefix="/api/v1", tags=["experiments"], responses=ERRORS)


@router.get("/experiments")
def history(
    repo: Records,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
    kind: Kind | None = None,
    problem_id: UUID | None = None,
) -> list[Summary]:
    return Memory(repo).page(limit, offset, kind, problem_id)


@router.get("/experiments/{id}", responses={404: {"model": ErrorEnvelope}})
def experiment(id: UUID, repo: Records) -> Experiment:
    try:
        return detail(Memory(repo), id)
    except NotFound:
        raise HTTPException(404) from None


@router.get("/analytics/routing")
def routing(repo: Records) -> list[RoutingMetrics]:
    return Memory(repo).routing()


@router.get("/analytics/benchmarks")
def benchmarks(repo: Records) -> list[BenchmarkMetrics]:
    return Memory(repo).benchmarks()
