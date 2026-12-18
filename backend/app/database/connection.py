"""SQLAlchemy 2 PostgreSQL engine and explicitly scoped sessions."""

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import BackendSettings


class Database:
    """Own one lazily connecting engine and its session factory per app."""

    def __init__(self, settings: BackendSettings) -> None:
        connect_args: dict[str, str | int] = {
            "connect_timeout": settings.db_connect_timeout_seconds,
            "options": (
                f"-c statement_timeout={settings.db_statement_timeout_ms} "
                f"-c lock_timeout={settings.db_statement_timeout_ms}"
            ),
            "sslmode": settings.db_sslmode,
        }
        if settings.db_sslrootcert is not None:
            connect_args["sslrootcert"] = str(settings.db_sslrootcert)

        self.engine: Engine = create_engine(
            settings.database_url(),
            connect_args=connect_args,
            pool_pre_ping=True,
            pool_size=5,
            max_overflow=5,
            pool_timeout=settings.db_pool_timeout_seconds,
            echo=False,
            hide_parameters=True,
        )
        self._session_factory = sessionmaker(self.engine, expire_on_commit=False)

    @contextmanager
    def session(self) -> Iterator[Session]:
        """Close/roll back on exit. Callers explicitly own transaction commits."""
        with self._session_factory() as session:
            yield session

    def dispose(self) -> None:
        """Release pooled connections during shutdown."""
        self.engine.dispose()
