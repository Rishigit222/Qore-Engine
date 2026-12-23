from pathlib import Path

import pytest
from pydantic import SecretStr, ValidationError

from app.config import BackendSettings, load_settings


def test_credentials_required() -> None:
    with pytest.raises(ValidationError):
        load_settings()


def test_settings_environment_and_secret_redaction(
    backend_settings: BackendSettings, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    assert backend_settings.db_password
    value = backend_settings.db_password.get_secret_value()
    dotenv = tmp_path / ".env"
    dotenv.write_text(
        f"QX_DB_NAME=qx_unit_test\nQX_DB_USER=qx_unit_test\nQX_DB_PASSWORD={value}\n"
        "QX_DB_PORT=5444\nQX_ENVIRONMENT=test\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("QX_DB_PORT", "5445")
    settings = load_settings(env_file=dotenv)
    assert settings.db_port == 5445
    assert settings.environment == "test"
    assert settings.database_url().drivername == "postgresql+psycopg"
    assert value not in repr(settings)
    assert value not in str(settings.database_url())
    assert value not in settings.model_dump_json()


def test_nonexistent_env_file(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        load_settings(env_file=tmp_path / "not-found")


@pytest.mark.parametrize("environment", ["staging", "production"])
def test_verified_tls_required(backend_settings: BackendSettings, environment: str) -> None:
    values = backend_settings.model_dump()
    values["environment"] = environment
    with pytest.raises(ValidationError, match="verify-full"):
        BackendSettings.model_validate(values)
    values["db_sslmode"] = "verify-full"
    values["redis_url"] = "rediss://localhost"
    validated = BackendSettings.model_validate(values)
    assert validated.db_sslmode == "verify-full"


def test_blank_password_and_invalid_timeout_rejected(backend_settings: BackendSettings) -> None:
    values = backend_settings.model_dump()
    values["db_password"] = SecretStr(" ")
    with pytest.raises(ValidationError):
        BackendSettings.model_validate(values)
    values = backend_settings.model_dump()
    values["db_statement_timeout_ms"] = 0
    with pytest.raises(ValidationError):
        BackendSettings.model_validate(values)


def test_url_preserves_password_metacharacters(backend_settings: BackendSettings) -> None:
    assert backend_settings.db_password
    value = backend_settings.db_password.get_secret_value() + "@:/%#"
    settings = BackendSettings.model_validate(
        {**backend_settings.model_dump(), "db_password": SecretStr(value)}
    )
    assert settings.database_url().password == value
    assert value not in str(settings.database_url())


def test_tenant_env(monkeypatch: pytest.MonkeyPatch, backend_settings: BackendSettings) -> None:
    from uuid import uuid4

    tenant = uuid4()
    values = backend_settings.model_dump(exclude={"tenant_id"})
    monkeypatch.setenv("QX_TENANT_ID", str(tenant))
    assert BackendSettings(**values).tenant_id == tenant
    monkeypatch.setenv("QX_TENANT_ID", "invalid")
    with pytest.raises(ValidationError):
        BackendSettings(**values)
