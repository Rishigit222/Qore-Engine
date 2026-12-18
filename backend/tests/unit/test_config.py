from pathlib import Path

import pytest
from pydantic import ValidationError

from qx.config import Settings, load_settings


def test_defaults() -> None:
    settings = load_settings()
    assert settings.environment == "local"
    assert settings.log_level == "INFO"


def test_environment_variables(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("QX_ENVIRONMENT", "production")
    monkeypatch.setenv("QX_LOG_LEVEL", "WARNING")
    settings = load_settings()
    assert settings.environment == "production"
    assert settings.log_level == "WARNING"


@pytest.mark.parametrize(
    ("variable", "value"),
    [
        ("QX_ENVIRONMENT", ""),
        ("QX_ENVIRONMENT", "live"),
        ("QX_LOG_LEVEL", ""),
        ("QX_LOG_LEVEL", "verbose"),
    ],
)
def test_invalid_environment(monkeypatch: pytest.MonkeyPatch, variable: str, value: str) -> None:
    monkeypatch.setenv(variable, value)
    with pytest.raises(ValidationError):
        load_settings()


def test_settings_are_immutable() -> None:
    settings = load_settings()
    with pytest.raises(ValidationError, match="frozen"):
        settings.log_level = "DEBUG"  # type: ignore[misc]


def test_explicit_dotenv_file(tmp_path: Path) -> None:
    dotenv = tmp_path / ".env"
    dotenv.write_text("QX_ENVIRONMENT=test\nQX_LOG_LEVEL=DEBUG\n", encoding="utf-8")
    settings = load_settings(env_file=dotenv)
    assert settings.environment == "test"
    assert settings.log_level == "DEBUG"


def test_environment_overrides_dotenv(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    dotenv = tmp_path / ".env"
    dotenv.write_text("QX_ENVIRONMENT=test\nQX_LOG_LEVEL=DEBUG\n", encoding="utf-8")
    monkeypatch.setenv("QX_LOG_LEVEL", "ERROR")
    assert load_settings(env_file=dotenv).log_level == "ERROR"


def test_no_implicit_dotenv(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".env").write_text("QX_ENVIRONMENT=production\n", encoding="utf-8")
    assert load_settings().environment == "local"


def test_explicit_missing_file_fails(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        load_settings(env_file=tmp_path / "missing.env")


def test_explicit_directory_is_not_a_file(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        load_settings(env_file=tmp_path)


def test_unknown_dotenv_field_fails(tmp_path: Path) -> None:
    dotenv = tmp_path / ".env"
    dotenv.write_text("QX_LOG_LEVLE=INFO\n", encoding="utf-8")
    with pytest.raises(ValidationError, match="extra"):
        load_settings(env_file=dotenv)


def test_settings_reject_unknown_constructor_fields() -> None:
    with pytest.raises(ValidationError, match="extra"):
        Settings(unexpected="value")  # type: ignore[call-arg]


def test_strict_constructor_rejects_non_string() -> None:
    with pytest.raises(ValidationError):
        Settings(log_level=10)  # type: ignore[arg-type]
