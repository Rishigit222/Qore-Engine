"""Real PostgreSQL tests; explicitly opt in using a disposable loopback test DB."""

import json
import os
import re
import secrets
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Annotated

import httpx2
import pytest
from alembic.config import Config
from alembic.migration import MigrationContext
from fastapi import Depends
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from alembic import command
from app.config import BackendSettings
from app.core.dependencies import get_session
from app.database.connection import Database
from app.main import create_app
from app.repositories.health import PostgresHealthRepository

pytestmark = pytest.mark.postgres


@pytest.fixture
def postgres_settings() -> BackendSettings:
    dsn = os.environ.get("TEST_DATABASE_URL")
    if not dsn:
        pytest.skip("Set TEST_DATABASE_URL to a disposable loopback PostgreSQL test database.")
    try:
        url = make_url(dsn)
    except Exception:
        pytest.fail("TEST_DATABASE_URL is invalid.", pytrace=False)
    if (
        url.drivername != "postgresql+psycopg"
        or url.host not in {"127.0.0.1", "localhost"}
        or not url.database
        or not url.database.endswith("_test")
        or not url.username
        or not url.password
        or url.query
    ):
        pytest.fail(
            "Use a disposable loopback PostgreSQL database with a _test suffix and credentials.",
            pytrace=False,
        )
    return BackendSettings(
        environment="test",
        db_host=url.host,
        db_port=url.port or 5432,
        db_name=url.database,
        db_user=url.username,
        db_password=SecretStr(url.password),
    )


@pytest.fixture
def database(postgres_settings: BackendSettings) -> Iterator[Database]:
    database = Database(postgres_settings)
    try:
        yield database
    finally:
        database.dispose()


def settings_environment(settings: BackendSettings) -> dict[str, str]:
    return {
        "QX_ENVIRONMENT": "test",
        "QX_DB_HOST": settings.db_host,
        "QX_DB_PORT": str(settings.db_port),
        "QX_DB_NAME": settings.db_name,
        "QX_DB_USER": settings.db_user,
        "QX_DB_PASSWORD": settings.db_password.get_secret_value(),
        "QX_DB_SSLMODE": "disable",
    }


def test_alembic_baseline_and_reversible_migration(
    postgres_settings: BackendSettings, database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    for key, value in settings_environment(postgres_settings).items():
        monkeypatch.setenv(key, value)
    config = Config("alembic.ini")
    command.upgrade(config, "head")
    with database.engine.connect() as connection:
        assert MigrationContext.configure(connection).get_current_revision() == "0003_features"
        assert sorted(inspect(connection).get_table_names()) == [
            "alembic_version",
            "qx_features",
            "qx_problems",
        ]
    command.downgrade(config, "base")
    with database.engine.connect() as connection:
        assert MigrationContext.configure(connection).get_current_revision() is None
    command.upgrade(config, "head")
    with database.engine.connect() as connection:
        assert MigrationContext.configure(connection).get_current_revision() == "0003_features"


def test_real_connection_and_session(database: Database) -> None:
    assert PostgresHealthRepository(database.engine).check() is True
    with database.session() as session:
        assert session.execute(text("SELECT 1")).scalar_one() == 1


def test_actual_db_readiness_and_session_injection(
    postgres_settings: BackendSettings,
) -> None:
    app = create_app(postgres_settings)

    @app.get("/test-only/session")
    def probe(session: Annotated[Session, Depends(get_session)]) -> dict[str, bool]:
        return {"connected": bool(session.execute(text("SELECT 1")).scalar_one() == 1)}

    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
        assert client.get("/ready").json()["database"] == "connected"
        assert client.get("/api/v1/system/info").status_code == 200
        assert client.get("/test-only/session").json() == {"connected": True}


def test_actual_bad_credentials_fail_readiness(
    postgres_settings: BackendSettings, capsys: pytest.CaptureFixture[str]
) -> None:
    invalid = secrets.token_urlsafe(32)
    settings = BackendSettings.model_validate(
        {**postgres_settings.model_dump(), "db_password": SecretStr(invalid)}
    )
    with TestClient(create_app(settings)) as client:
        assert client.get("/health").status_code == 200
        response = client.get("/ready")
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "service_not_ready"
        assert invalid not in response.text
        assert settings.db_user not in response.text
    assert invalid not in capsys.readouterr().err


def test_real_http_process_with_postgres(
    postgres_settings: BackendSettings, tmp_path: Path
) -> None:
    log_path = tmp_path / "backend.log"
    with log_path.open("w", encoding="utf-8") as log:
        process = subprocess.Popen(
            [sys.executable, "-m", "app.server", "--port", "0"],
            env={**os.environ, **settings_environment(postgres_settings)},
            stdout=log,
            stderr=subprocess.STDOUT,
        )
        try:
            deadline = time.monotonic() + 15
            base_url: str | None = None
            while time.monotonic() < deadline:
                contents = log_path.read_text(encoding="utf-8")
                match = re.search(r"Uvicorn running on (http://127\.0\.0\.1:\d+)", contents)
                if match:
                    base_url = match.group(1)
                    break
                assert process.poll() is None, "Backend process exited before startup."
                time.sleep(0.05)
            assert base_url is not None, "Backend did not bind within the startup budget."
            with httpx2.Client(base_url=base_url, timeout=8, trust_env=False) as client:
                for route, expected in [
                    ("/health", "alive"),
                    ("/ready", "ready"),
                ]:
                    response = client.get(route)
                    assert response.status_code == 200
                    assert response.json()["status"] == expected
                    assert "X-Request-ID" in response.headers
                ready = client.get("/ready")
                assert ready.json()["database"] == "connected"
                info = client.get("/api/v1/system/info")
                assert info.status_code == 200
                assert info.json()["api_version"] == "v1"
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=12)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)
    log_text = log_path.read_text(encoding="utf-8")
    assert postgres_settings.db_password.get_secret_value() not in log_text
    entries = [json.loads(line) for line in log_text.splitlines() if line.startswith("{")]
    assert any(item.get("route") == "/ready" and item.get("status_code") == 200 for item in entries)


def test_migration_auth_failure_is_sanitized(
    postgres_settings: BackendSettings,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    for key, value in settings_environment(postgres_settings).items():
        monkeypatch.setenv(key, value)
    invalid = secrets.token_urlsafe(32)
    monkeypatch.setenv("QX_DB_PASSWORD", invalid)
    with pytest.raises(SystemExit) as exc:
        command.current(Config("alembic.ini"))
    assert exc.value.code == 1
    output = capsys.readouterr().err
    assert "migration database operation failed" in output
    assert invalid not in output


def test_problem_api(
    database: Database, postgres_settings: BackendSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    from uuid import uuid4

    from app.schemas.problems import QXProblem

    for key, value in settings_environment(postgres_settings).items():
        monkeypatch.setenv(key, value)
    command.upgrade(Config("alembic.ini"), "head")
    path = "/api/v1/problems"
    body = json.loads(Path("examples/problem.json").read_text())
    with TestClient(create_app(postgres_settings)) as client:
        assert client.post(path, json={**body, "problem_id": "forged"}).status_code == 422
        assert client.get(path + "?limit=101").status_code == 422
        assert client.get(path + "/bad").status_code == 422
        assert client.get(path + "/" + str(uuid4())).status_code == 404
        assert client.get(path).json() == []
        created = client.post(path, json=body)
        assert created.status_code == 201
        first = QXProblem.model_validate_json(created.content)
        second = client.post(path, json=body).json()
        assert second["problem_id"] != str(first.problem_id)
    with TestClient(create_app(postgres_settings)) as client:
        assert client.get(f"{path}/{first.problem_id}").json() == created.json()
        ordered = sorted([created.json(), second], key=lambda row: row["problem_id"])
        assert client.get(path).json() == ordered
        assert client.get(path + "?limit=1&offset=1").json() == ordered[1:]
        endpoint = f"{path}/{first.problem_id}/features"
        assert client.post(f"{path}/{uuid4()}/features").status_code == 404
        assert client.post(endpoint, json={}).status_code == 422
        basic = client.post(endpoint).json()
        assert basic["cloud"] is None and basic["variable_count"] == 1
        placement = json.loads(Path("examples/placement.json").read_text())
        result = client.post(endpoint, json=placement).json()
        assert result["cloud"]["region_compatibility"] == 0.75
        assert client.post(endpoint, json=placement).json() == result
    with database.session() as session:
        rows = session.execute(
            text("SELECT vector, placement FROM qx_features WHERE problem_id=:id"),
            {"id": first.problem_id},
        ).all()
        assert len(rows) == 2
        assert (result, placement) in rows and (basic, None) in rows
