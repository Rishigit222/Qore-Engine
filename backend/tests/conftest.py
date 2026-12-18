"""Test isolation for process-level QX settings."""

import os
import secrets

import pytest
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
