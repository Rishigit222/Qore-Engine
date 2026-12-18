"""Thin HTTP routes: all readiness behavior is owned by the service."""

from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.dependencies import get_system_service
from app.schemas.system import DatabaseReady, SystemInfo
from app.services.system import SystemService
from qx.api.schemas import ErrorEnvelope, LiveHealth, ReadyHealth

router = APIRouter(tags=["system"])
SystemDependency = Annotated[SystemService, Depends(get_system_service)]
_NOT_READY: dict[int | str, dict[str, object]] = {
    503: {"model": ErrorEnvelope, "description": "Process or database not ready"}
}


@router.get("/health", response_model=LiveHealth)
@router.get("/api/v1/health/live", response_model=LiveHealth, include_in_schema=False)
def health(service: SystemDependency) -> LiveHealth:
    return service.liveness()


@router.get("/ready", response_model=DatabaseReady, responses=_NOT_READY)
def ready(service: SystemDependency) -> DatabaseReady:
    return service.readiness()


@router.get(
    "/api/v1/health/ready",
    response_model=ReadyHealth,
    responses=_NOT_READY,
    include_in_schema=False,
)
def legacy_ready(service: SystemDependency) -> ReadyHealth:
    return service.legacy_readiness()


@router.get("/api/v1/system/info", response_model=SystemInfo)
def system_info(service: SystemDependency) -> SystemInfo:
    return service.info()
