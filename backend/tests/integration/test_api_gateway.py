import json
from collections.abc import Iterator
from importlib.metadata import version
from uuid import UUID

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import BaseModel
from starlette.responses import StreamingResponse

from qx.api.app import create_app
from qx.api.schemas import ErrorEnvelope
from qx.config import Settings

LIVE = "/api/v1/health/live"
READY = "/api/v1/health/ready"


def test_real_lifespan_transitions_and_isolated_apps() -> None:
    app = create_app()
    other_app = create_app()
    client = TestClient(app)
    assert client.get(LIVE).status_code == 200
    unavailable = client.get(READY)
    assert unavailable.status_code == 503
    assert unavailable.json()["error"]["code"] == "service_not_ready"

    with TestClient(app) as started:
        assert started.get(LIVE).json() == {
            "status": "alive",
            "service": "qx-backend",
            "version": version("qx-backend"),
        }
        ready = started.get(READY)
        assert ready.status_code == 200
        assert ready.json() == {
            "status": "ready",
            "service": "qx-backend",
            "version": version("qx-backend"),
        }
        assert TestClient(other_app).get(READY).status_code == 503

    assert client.get(READY).status_code == 503


def test_local_openapi_and_documentation() -> None:
    with TestClient(create_app()) as client:
        schema = client.get("/openapi.json")
        assert schema.status_code == 200
        paths = schema.json()["paths"]
        assert set(paths) == {LIVE, READY}
        assert "503" in paths[READY]["get"]["responses"]
        assert "500" in paths[LIVE]["get"]["responses"]
        assert client.get("/docs").status_code == 200
        assert client.get("/redoc").status_code == 200


@pytest.mark.parametrize("environment", ["staging", "production"])
def test_docs_disabled_in_nonlocal_environments(environment: str) -> None:
    settings = Settings.model_validate({"environment": environment})
    with TestClient(create_app(settings)) as client:
        for path in ("/docs", "/redoc", "/openapi.json"):
            assert client.get(path).status_code == 404
        assert client.get(READY).status_code == 200


def test_request_ids_and_response_headers() -> None:
    with TestClient(create_app()) as client:
        first = client.get(LIVE, headers={"X-Request-ID": "client-controlled"})
        second = client.get(LIVE)
    first_id = UUID(first.headers["X-Request-ID"])
    second_id = UUID(second.headers["X-Request-ID"])
    assert first_id != second_id
    assert first.headers["Cache-Control"] == "no-store"
    assert first.headers["X-Content-Type-Options"] == "nosniff"
    assert first_id.version == 4


@pytest.mark.parametrize(
    ("method", "path", "status", "code"),
    [
        ("GET", "/api/v1/unknown", 404, "not_found"),
        ("POST", LIVE, 405, "method_not_allowed"),
        ("GET", f"{LIVE}/", 404, "not_found"),
    ],
)
def test_routing_error_envelopes(method: str, path: str, status: int, code: str) -> None:
    with TestClient(create_app()) as client:
        response = client.request(method, path)
    assert response.status_code == status
    envelope = ErrorEnvelope.model_validate_json(response.content)
    assert str(envelope.request_id) == response.headers["X-Request-ID"]
    assert envelope.error.code == code
    if status == 405:
        assert "GET" in response.headers["Allow"]


def test_validation_errors_are_sanitized() -> None:
    app = create_app()

    class TestBody(BaseModel):
        amount: int

    @app.post("/test-only/validate")
    async def validate(body: TestBody) -> TestBody:
        return body

    with TestClient(app) as client:
        response = client.post("/test-only/validate", json={"amount": "private-input"})
        malformed = client.post(
            "/test-only/validate",
            content=b'{"private-input"',
            headers={"Content-Type": "application/json"},
        )
    for result in (response, malformed):
        assert result.status_code == 422
        assert result.json()["error"]["code"] == "invalid_request"
        assert result.json()["request_id"] == result.headers["X-Request-ID"]
        assert "private-input" not in result.text


def test_http_exception_preserves_auth_header_without_echoing_detail() -> None:
    app = create_app()

    @app.get("/test-only/auth")
    async def denied() -> None:
        raise HTTPException(
            status_code=401, detail="private-detail", headers={"WWW-Authenticate": "Bearer"}
        )

    with TestClient(app) as client:
        response = client.get("/test-only/auth")
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"
    assert response.json()["error"]["code"] == "unauthorized"
    assert "private-detail" not in response.text


def test_unexpected_error_sanitized_and_logged(capsys: pytest.CaptureFixture[str]) -> None:
    app = create_app()

    @app.get("/test-only/failed")
    async def fail() -> None:
        raise RuntimeError("private-exception-detail")

    with TestClient(app) as client:
        response = client.get("/test-only/failed")
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_server_error"
    assert response.json()["request_id"] == response.headers["X-Request-ID"]
    assert "private-exception-detail" not in response.text
    logs = capsys.readouterr().err
    assert "private-exception-detail" not in logs
    entry = json.loads(logs)
    assert entry["status_code"] == 500
    assert entry["level"] == "ERROR"
    assert entry["request_id"] == response.headers["X-Request-ID"]


def test_access_logs_redact_raw_inputs(capsys: pytest.CaptureFixture[str]) -> None:
    with TestClient(create_app()) as client:
        live = client.get(
            f"{LIVE}?secret=private-query",
            headers={"X-Request-ID": "private-id", "Authorization": "Bearer private-credential"},
        )
        missing = client.request("PRIVATE_METHOD", "/private-path?secret=private-query")

    log_text = capsys.readouterr().err
    for private_input in (
        "private-query",
        "private-id",
        "private-credential",
        "private-path",
        "PRIVATE_METHOD",
    ):
        assert private_input not in log_text
    entries = [json.loads(line) for line in log_text.splitlines()]
    assert len(entries) == 2
    assert entries[0]["request_id"] == live.headers["X-Request-ID"]
    assert entries[0]["route"] == LIVE
    assert entries[0]["duration_ms"] >= 0
    assert entries[0]["completed"] is True
    assert entries[1]["request_id"] == missing.headers["X-Request-ID"]
    assert entries[1]["route"] is None
    assert entries[1]["method"] == "OTHER"
    assert entries[1]["level"] == "WARNING"


def test_log_level_is_honored(capsys: pytest.CaptureFixture[str]) -> None:
    with TestClient(create_app(Settings(log_level="WARNING"))) as client:
        assert client.get(LIVE).status_code == 200
        assert client.get("/not-found").status_code == 404
    entries = capsys.readouterr().err.splitlines()
    assert len(entries) == 1
    assert json.loads(entries[0])["level"] == "WARNING"


def test_started_response_is_not_replaced_by_second_error(
    capsys: pytest.CaptureFixture[str],
) -> None:
    app = create_app()

    def interrupted_body() -> Iterator[bytes]:
        yield b"first"
        raise RuntimeError("private-stream-error")

    @app.get("/test-only/stream")
    async def stream() -> StreamingResponse:
        return StreamingResponse(interrupted_body())

    with TestClient(app) as client, pytest.raises(RuntimeError, match="HTTP response interrupted"):
        client.get("/test-only/stream")
    log_text = capsys.readouterr().err
    assert "private-stream-error" not in log_text
    entry = json.loads(log_text)
    assert entry["status_code"] == 200
    assert entry["completed"] is False
    assert entry["level"] == "ERROR"


def test_path_parameters_are_not_logged(capsys: pytest.CaptureFixture[str]) -> None:
    app = create_app()

    @app.get("/test-only/items/{item_id}")
    async def item(item_id: str) -> dict[str, bool]:
        return {"found": bool(item_id)}

    with TestClient(app) as client:
        response = client.get("/test-only/items/private-item-id")
    assert response.status_code == 200
    log_text = capsys.readouterr().err
    assert "private-item-id" not in log_text
    assert json.loads(log_text)["route"] == "/test-only/items/{item_id}"


def test_response_validation_failure_is_sanitized(
    capsys: pytest.CaptureFixture[str],
) -> None:
    from qx.api.schemas import LiveHealth

    app = create_app()

    @app.get("/test-only/invalid-response", response_model=LiveHealth)
    async def invalid_response() -> dict[str, str]:
        return {"unexpected": "private-response-value"}

    with TestClient(app) as client:
        result = client.get("/test-only/invalid-response")
    assert result.status_code == 500
    assert result.json()["error"]["code"] == "internal_server_error"
    assert "private-response-value" not in result.text
    logs = capsys.readouterr().err
    assert "private-response-value" not in logs
    assert json.loads(logs)["unhandled_error"] is True
