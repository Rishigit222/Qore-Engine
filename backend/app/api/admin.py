from typing import Annotated

from fastapi import APIRouter, Query

from app.api.classical import Deps
from app.core.security import ERRORS, Current
from app.schemas.security import Event, Usage

router = APIRouter(prefix="/api/v1/admin", tags=["administration"], responses=ERRORS)


@router.get("/usage")
def usage(user: Current, deps: Deps) -> Usage:
    return deps.controls.usage(user.tenant_id)


@router.get("/audit")
def audit(
    user: Current, deps: Deps, limit: Annotated[int, Query(ge=1, le=100)] = 25
) -> list[Event]:
    return deps.controls.events(user.tenant_id, limit)
