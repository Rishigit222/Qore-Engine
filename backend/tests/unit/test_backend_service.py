import logging
from pathlib import Path
from unittest.mock import MagicMock, Mock

import pytest
from sqlalchemy import Engine
from sqlalchemy.exc import SQLAlchemyError

from app.config import BackendSettings
from app.core.exceptions import ServiceNotReady
from app.database.connection import Database
from app.repositories.health import PostgresHealthRepository
from app.services.system import RuntimeState, SystemService


class FakeHealthRepository:
    """Test-only health adapter; production never uses it."""

    def __init__(self, available: bool) -> None:
        self.available = available
        self.calls = 0

    def check(self) -> bool:
        self.calls += 1
        return self.available


def test_service_lifecycle_and_database_health() -> None:
    runtime = RuntimeState()
    repository = FakeHealthRepository(True)
    service = SystemService(
        version="test", environment="test", runtime=runtime, health_repository=repository
    )
    assert service.liveness().status == "alive"
    assert service.info().environment == "test"
    with pytest.raises(ServiceNotReady):
        service.readiness()
    assert repository.calls == 0
    runtime.started = True
    assert service.readiness().database == "connected"
    assert service.legacy_readiness().status == "ready"
    repository.available = False
    with pytest.raises(ServiceNotReady):
        service.readiness()
    runtime.started = False
    assert service.liveness().status == "alive"


def test_database_repository_handles_driver_error() -> None:
    engine = Mock(spec=Engine)
    engine.connect.side_effect = SQLAlchemyError("private database failure")
    assert PostgresHealthRepository(engine).check() is False


def test_engine_creation_and_cleanup_is_lazy(
    backend_settings: BackendSettings, tmp_path: Path
) -> None:
    settings = BackendSettings.model_validate(
        {**backend_settings.model_dump(), "db_sslrootcert": tmp_path / "certificate.pem"}
    )
    database = Database(settings)
    try:
        assert database.engine.url.drivername == "postgresql+psycopg"
        assert database.engine.hide_parameters
        with database.session() as session:
            assert session.bind is database.engine
    finally:
        database.dispose()


def test_database_probe_rejects_unexpected_scalar() -> None:
    engine = MagicMock(spec=Engine)
    connection = engine.connect.return_value.__enter__.return_value
    connection.execute.return_value.scalar_one.return_value = 0
    assert not PostgresHealthRepository(engine).check()


def test_logging_module_does_not_change_root_configuration(
    backend_settings: BackendSettings,
) -> None:
    from app.main import create_app

    root = logging.getLogger()
    before = (root.level, tuple(root.handlers))
    create_app(backend_settings)
    assert (root.level, tuple(root.handlers)) == before
