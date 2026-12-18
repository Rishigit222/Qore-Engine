"""Typed, immutable configuration for the QX backend foundation."""

from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

Environment = Literal["local", "test", "staging", "production"]
LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]


class Settings(BaseSettings):
    """Foundation settings only; no credentials or service clients are loaded."""

    model_config = SettingsConfigDict(
        env_prefix="QX_",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="forbid",
        strict=True,
        frozen=True,
        hide_input_in_errors=True,
    )

    environment: Environment = "local"
    log_level: LogLevel = "INFO"


def load_settings(*, env_file: Path | None = None) -> Settings:
    """Read process environment and, only if explicitly requested, a dotenv file.

    Explicit dotenv files must exist. Process environment variables override
    dotenv entries. No network operations or global configuration mutation occur.
    """
    if env_file is not None and not env_file.is_file():
        raise FileNotFoundError("Explicit configuration file is not a regular file.")

    return Settings(_env_file=env_file)
