"""Immutable environment settings; PostgreSQL credentials have no defaults."""

from pathlib import Path
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import Field, SecretStr, StringConstraints, field_validator, model_validator
from sqlalchemy import URL

from qx.config import Settings

Nonblank = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
SSLMode = Literal["disable", "require", "verify-ca", "verify-full"]


class BackendSettings(Settings):
    """Validate connection details before any service is initialized."""

    tenant_id: UUID | None = None

    @field_validator("tenant_id", mode="before")
    @classmethod
    def parse_tenant(cls, value: object) -> object:
        if value == "":
            return None
        return UUID(value) if isinstance(value, str) else value

    login_per_minute: int = Field(10, ge=1, le=10000)
    requests_per_minute: int = Field(600, ge=1, le=100000)
    daily_cap_microusd: int = Field(0, ge=0, le=10**12)
    bedrock_request_microusd: int = Field(0, ge=0, le=10**10)
    telemetry_enabled: bool = False
    tls_cert: Path | None = None
    tls_key: Path | None = None
    db_iam_region: Nonblank | None = None
    queue_backend: Literal["redis", "sqs", "step_functions", "mock"] = "redis"
    redis_url: SecretStr = SecretStr("redis://127.0.0.1:6379/0")
    queue_region: Nonblank | None = None
    sqs_url: Nonblank | None = None
    state_machine_arn: Nonblank | None = None

    quantum_enabled: bool = True
    braket_enabled: bool = False
    braket_device_arn: str = Field(
        default="", pattern=r"^$|^arn:aws:braket:[a-z0-9-]+::device/qpu/[A-Za-z0-9._/-]+$"
    )
    braket_bucket: str = ""
    braket_task_microusd: int = Field(default=0, ge=0, le=10**10)
    braket_shot_microusd: int = Field(default=0, ge=0, le=10**10)
    braket_cap_microusd: int = Field(default=0, ge=0, le=10**10)

    ai_provider: Literal["mock", "bedrock"] = "mock"
    bedrock_model_id: Nonblank | None = None
    bedrock_region: Nonblank | None = None
    db_host: Nonblank = "127.0.0.1"
    db_port: Annotated[int, Field(ge=1, le=65535)] = 5432
    db_name: Nonblank
    db_user: Nonblank
    db_password: SecretStr | None = Field(default=None, repr=False, min_length=1)
    db_sslmode: SSLMode = "disable"
    db_sslrootcert: Path | None = None
    db_connect_timeout_seconds: Annotated[int, Field(ge=1, le=30)] = 3
    db_statement_timeout_ms: Annotated[int, Field(ge=100, le=30000)] = 3000
    db_pool_timeout_seconds: Annotated[int, Field(ge=1, le=30)] = 3

    @field_validator("db_password")
    @classmethod
    def reject_blank_password(cls, value: SecretStr | None) -> SecretStr | None:
        if value is None:
            return None
        if not value.get_secret_value().strip():
            raise ValueError("Database password must not be blank.")
        return value

    @model_validator(mode="after")
    def require_verified_tls(self) -> Self:
        if self.queue_backend == "mock" and self.environment not in {"local", "test"}:
            raise ValueError("Mock queue is local only")
        if self.queue_backend in {"sqs", "step_functions"} and not (
            self.queue_region and self.sqs_url
        ):
            raise ValueError("SQS URL and region required")
        if self.queue_backend == "step_functions" and not self.state_machine_arn:
            raise ValueError("State machine ARN required")
        if self.braket_enabled and not (
            self.braket_device_arn
            and self.braket_bucket.strip()
            and self.braket_task_microusd
            and self.braket_shot_microusd
            and self.braket_cap_microusd
        ):
            raise ValueError("Braket requires QPU ARN, bucket, prices and spending cap")
        if self.ai_provider == "bedrock" and not (self.bedrock_model_id and self.bedrock_region):
            raise ValueError("Bedrock requires model ID and region")
        if self.environment in {"staging", "production"} and self.db_sslmode != "verify-full":
            raise ValueError("Staging and production require db_sslmode=verify-full.")
        if bool(self.db_iam_region) == bool(self.db_password):
            raise ValueError("Choose one database authentication method")
        if self.db_iam_region and self.db_sslmode != "verify-full":
            raise ValueError("IAM requires verify-full")
        if bool(self.tls_cert) != bool(self.tls_key):
            raise ValueError("Provide both TLS key and certificate")
        if self.environment in {"staging", "production"}:
            if self.queue_backend == "redis" and not self.redis_url.get_secret_value().startswith(
                "rediss://"
            ):
                raise ValueError("Redis TLS required")
            if self.sqs_url and not self.sqs_url.startswith("https://"):
                raise ValueError("SQS TLS required")
            if self.ai_provider == "bedrock" and not (
                self.bedrock_request_microusd and self.daily_cap_microusd
            ):
                raise ValueError("Bedrock requires request and daily budgets")
            if self.braket_enabled and not self.daily_cap_microusd:
                raise ValueError("Braket requires daily budget")
        return self

    def database_url(self) -> URL:
        """Build without interpolating credentials into a connection string."""
        return URL.create(
            "postgresql+psycopg",
            username=self.db_user,
            password=self.db_password.get_secret_value() if self.db_password else None,
            host=self.db_host,
            port=self.db_port,
            database=self.db_name,
        )


def load_settings(*, env_file: Path | None = None) -> BackendSettings:
    """Environment takes priority; dotenv files are explicit, never implicit."""
    if env_file is not None and not env_file.is_file():
        raise FileNotFoundError("Explicit configuration file is not a regular file.")
    # Required fields are loaded and validated by pydantic-settings.
    return BackendSettings(_env_file=env_file)
