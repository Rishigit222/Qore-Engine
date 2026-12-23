import json
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.config import BackendSettings
from app.database.connection import Database
from app.main import create_app


def test_telemetry(backend_settings: BackendSettings, capsys: pytest.CaptureFixture[str]) -> None:
    app = create_app(backend_settings.model_copy(update={"telemetry_enabled": True}))
    with TestClient(app, base_url="https://testserver") as client:
        response = client.get("/health?secret=do-not-log")
        assert response.headers["strict-transport-security"] == "max-age=31536000"
    output = capsys.readouterr().out
    assert "do-not-log" not in output
    metric = next(json.loads(line) for line in output.splitlines() if '"_aws"' in line)
    assert metric["status"] == 200 and metric["Errors"] == 0
    assert metric["Latency"] >= 0 and len(metric["trace_id"]) == 32


def test_iam(backend_settings: BackendSettings, monkeypatch: pytest.MonkeyPatch) -> None:
    data = {
        **backend_settings.model_dump(),
        "db_iam_region": "us-east-1",
        "db_sslmode": "verify-full",
    }
    with pytest.raises(ValidationError):
        BackendSettings.model_validate(data)
    data["db_password"] = None
    db = Database(BackendSettings.model_validate(data))
    rds = Mock()
    rds.generate_db_auth_token.side_effect = ["first", "second"]
    monkeypatch.setattr("boto3.client", Mock(return_value=rds))
    connect = Mock(side_effect=RuntimeError("stop before network"))
    monkeypatch.setattr(db.engine.dialect, "connect", connect)
    for token in ("first", "second"):
        with pytest.raises(RuntimeError, match="stop before network"):
            db.engine.connect()
        assert connect.call_args.kwargs["password"] == token
    db.dispose()


@pytest.mark.parametrize(
    "bad",
    [
        {"queue_backend": "redis", "redis_url": "redis://localhost"},
        {"sqs_url": "http://localhost"},
        {"tls_key": "/scratch/key.pem"},
        {"ai_provider": "bedrock", "bedrock_model_id": "model", "bedrock_region": "us-east-1"},
    ],
)
def test_production_guards(backend_settings: BackendSettings, bad: dict[str, str]) -> None:
    base = {
        **backend_settings.model_dump(),
        "environment": "production",
        "db_sslmode": "verify-full",
        "queue_backend": "sqs",
        "sqs_url": "https://example.org",
        "queue_region": "us-east-1",
    }
    BackendSettings.model_validate(base)
    with pytest.raises(ValidationError):
        BackendSettings.model_validate({**base, **bad})
