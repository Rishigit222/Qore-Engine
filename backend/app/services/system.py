"""Health and system metadata application logic, independent of HTTP."""

from dataclasses import dataclass

from app.core.exceptions import ServiceNotReady
from app.repositories.health import HealthRepository
from app.schemas.system import DatabaseReady, SystemInfo
from qx.api.schemas import LiveHealth, ReadyHealth
from qx.config import Environment


@dataclass(slots=True)
class RuntimeState:
    started: bool = False


class SystemService:
    def __init__(
        self,
        *,
        version: str,
        environment: Environment,
        runtime: RuntimeState,
        health_repository: HealthRepository,
    ) -> None:
        self._version = version
        self._environment = environment
        self._runtime = runtime
        self._health_repository = health_repository

    def liveness(self) -> LiveHealth:
        return LiveHealth(version=self._version)

    def readiness(self) -> DatabaseReady:
        if not self._runtime.started or not self._health_repository.check():
            raise ServiceNotReady()
        return DatabaseReady(version=self._version)

    def legacy_readiness(self) -> ReadyHealth:
        ready = self.readiness()
        return ReadyHealth(version=ready.version)

    def info(self) -> SystemInfo:
        return SystemInfo(version=self._version, environment=self._environment)
