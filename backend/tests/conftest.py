"""Test isolation for process-level QX settings."""

import os
import secrets
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.config import BackendSettings


@pytest.fixture(autouse=True)
def isolate_qx_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Prevent a developer's QX variables from changing test outcomes."""
    for key in os.environ:
        if key.upper().startswith("QX_"):
            monkeypatch.delenv(key, raising=False)


@pytest.fixture
def backend_settings() -> BackendSettings:
    """Synthetic settings for unit tests; not a real credential or mock DB."""
    return BackendSettings(
        environment="test",
        db_name="qx_unit_test",
        db_user="qx_unit_test",
        db_password=SecretStr(secrets.token_urlsafe(16)),
    )


@pytest.fixture
def compiler_client(backend_settings: BackendSettings) -> Iterator[TestClient]:
    """Isolate compiler tests from PostgreSQL. Real sessions run in the DB suite."""
    from datetime import UTC, datetime, timedelta
    from uuid import uuid4

    from app.core.security import current_user
    from app.main import create_app
    from app.schemas.auth import Identity

    app = create_app(backend_settings)
    user = Identity(
        role="operator",
        tenant_id=uuid4(),
        user_id=uuid4(),
        username="tester",
        expires_at=datetime.now(UTC) + timedelta(hours=1),
        csrf_token=secrets.token_hex(32),
    )
    app.dependency_overrides[current_user] = lambda: user
    with TestClient(app, headers={"X-QX-CSRF": user.csrf_token}) as client:
        yield client
