"""Explicit, app-scoped dependency injection for services and sessions."""

from collections.abc import Iterator
from dataclasses import dataclass
from typing import cast
from uuid import UUID

from fastapi import Request
from sqlalchemy.orm import Session

from app.core.queues import Queue
from app.core.telemetry import Telemetry
from app.database.connection import Database
from app.repositories.security import Controls
from app.services.auth import Auth
from app.services.system import SystemService
from app.solvers.registry import SolverRegistry


@dataclass(frozen=True, slots=True)
class Dependencies:
    auth: Auth
    controls: Controls
    telemetry: Telemetry
    queue: Queue
    tenant_pin: UUID | None
    solvers: SolverRegistry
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
