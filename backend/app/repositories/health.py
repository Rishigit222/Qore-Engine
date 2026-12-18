"""Independent PostgreSQL health probe, not a simulation or cached flag."""

from typing import Protocol

from sqlalchemy import Engine, text
from sqlalchemy.exc import SQLAlchemyError


class HealthRepository(Protocol):
    """Small interface for independent service testing."""

    def check(self) -> bool: ...


class PostgresHealthRepository:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def check(self) -> bool:
        """Acquire a real connection and execute SELECT 1; fail closed."""
        try:
            with self._engine.connect() as connection:
                result: object = connection.execute(text("SELECT 1")).scalar_one()
                return result == 1
        except SQLAlchemyError:
            # Connection/driver errors may contain credentials or topology.
            # The HTTP boundary emits only a sanitized 503 and correlation ID.
            return False
