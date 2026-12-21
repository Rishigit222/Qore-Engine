"""Explicit, app-scoped dependency injection for services and sessions."""

from collections.abc import Iterator
from dataclasses import dataclass
from typing import cast
from uuid import UUID

from fastapi import HTTPException, Request
from sqlalchemy.orm import Session

from app.database.connection import Database
from app.services.system import SystemService


@dataclass(frozen=True, slots=True)
class Dependencies:
    tenant_id: UUID | None
    database: Database
    system: SystemService


def get_dependencies(request: Request) -> Dependencies:
    return cast(Dependencies, request.app.state.dependencies)


def get_system_service(request: Request) -> SystemService:
    return get_dependencies(request).system


def get_session(request: Request) -> Iterator[Session]:
    """Inject one scoped SQLAlchemy session per request that needs one."""
    with get_dependencies(request).database.session() as session:
        yield session


def get_tenant_id(request: Request) -> UUID:
    """Deployment scope only, never accept a caller-selected tenant."""
    tenant_id = get_dependencies(request).tenant_id
    if tenant_id is None:
        raise HTTPException(503)
    return tenant_id
