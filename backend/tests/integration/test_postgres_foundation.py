"""Real PostgreSQL tests; explicitly opt in using a disposable loopback test DB."""

import json
import os
import re
import secrets
import subprocess
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Annotated
from uuid import UUID

import httpx2
import pytest
from alembic.config import Config
from alembic.migration import MigrationContext
from fastapi import Depends, FastAPI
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
from app.schemas.auth import Role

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
    redis_url = os.environ.get("TEST_REDIS_URL")
    if redis_url and not re.fullmatch(r"redis://127[.]0[.]0[.]1:[0-9]+/15", redis_url):
        pytest.fail("Use a disposable loopback Redis instance on database 15")
    return BackendSettings(
        queue_backend="redis" if redis_url else "mock",
        redis_url=SecretStr(redis_url or "redis://127.0.0.1:6379/15"),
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
    assert settings.db_password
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
    from uuid import UUID, uuid4

    config = Config("alembic.ini")
    command.upgrade(config, "0003_features")
    key_id = uuid4()
    doc = Path("examples/problem.json").read_text()
    with database.engine.begin() as conn:
        conn.execute(
            text("INSERT INTO qx_problems(id,document) VALUES (:id,:doc)"),
            {"id": key_id, "doc": doc},
        )
        conn.execute(
            text(
                "INSERT INTO qx_features(problem_id,schema_version,input_digest,vector) "
                "VALUES (:id,'1.0.0','old','{}')"
            ),
            {"id": key_id},
        )
    command.upgrade(config, "head")
    with database.engine.connect() as conn:
        row = conn.execute(
            text(
                "SELECT p.tenant_id,f.tenant_id,p.document,f.vector "
                "FROM qx_problems p JOIN qx_features f ON p.id=f.problem_id WHERE p.id=:id"
            ),
            {"id": key_id},
        ).one()
        assert tuple(row) == (UUID(int=0), UUID(int=0), json.loads(doc), {})
    command.check(config)
    with database.engine.connect() as connection:
        assert MigrationContext.configure(connection).get_current_revision() == "0012_security"
        assert sorted(inspect(connection).get_table_names()) == [
            "alembic_version",
            "qx_accounts",
            "qx_audit",
            "qx_benchmarks",
            "qx_confirmations",
            "qx_counters",
            "qx_decisions",
            "qx_executions",
            "qx_features",
            "qx_jobs",
            "qx_learning_grants",
            "qx_problems",
            "qx_router_models",
            "qx_sessions",
        ]
    command.downgrade(config, "base")
    with database.engine.connect() as connection:
        assert MigrationContext.configure(connection).get_current_revision() is None
    command.upgrade(config, "head")
    with database.engine.connect() as connection:
        assert MigrationContext.configure(connection).get_current_revision() == "0012_security"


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
    assert postgres_settings.db_password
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
    account = make_account(database, uuid4())
    body = json.loads(Path("examples/problem.json").read_text())
    with signed_in(create_app(postgres_settings), account) as client:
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
    with signed_in(create_app(postgres_settings), account) as client:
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


def test_tenant_isolation(
    postgres_settings: BackendSettings, database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    from uuid import uuid4

    from sqlalchemy.exc import IntegrityError

    for key, value in settings_environment(postgres_settings).items():
        monkeypatch.setenv(key, value)
    config = Config("alembic.ini")
    command.upgrade(config, "head")
    a, b = uuid4(), uuid4()
    app = create_app(postgres_settings)
    account_a, account_b = make_account(database, a), make_account(database, b)
    path = "/api/v1/problems"
    data = json.loads(Path("examples/cloud-problem.json").read_text())
    with signed_in(app, account_a) as owner, signed_in(app, account_b) as other:
        assert owner.post(path, json={**data, "tenant_id": str(b)}).status_code == 422
        created = owner.post(path, json=data)
        assert created.status_code == 201
        item = created.json()
        url = path + "/" + item["problem_id"]
        assert owner.get(url).json() == item
        assert owner.get(path).json() == [item]
        assert other.get(path).json() == []
        assert other.get(url, headers={"X-Tenant-ID": str(a)}).status_code == 404
        assert other.post(url + "/features").status_code == 404
        result = owner.post(url + "/features").json()
        assert result["cloud"]["workload_count"] == 2
        assert owner.post(url + "/features", json=data["placement"]).json() == result
        assert other.post(path, json=data).status_code == 201
        assert owner.get(path).json() == [item]
    with database.engine.connect() as conn:
        feature = conn.execute(
            text("SELECT tenant_id,placement FROM qx_features WHERE problem_id=:id"),
            {"id": item["problem_id"]},
        ).one()
        assert tuple(feature) == (a, data["placement"])
    with pytest.raises(IntegrityError) as caught, database.engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO qx_features(tenant_id,problem_id,schema_version,input_digest,vector) "
                "VALUES (:tenant,:id,'1.0.0','wrong','{}')"
            ),
            {"tenant": b, "id": item["problem_id"]},
        )
    assert getattr(caught.value.orig, "sqlstate", None) == "23503"
    with pytest.raises(SystemExit) as exc:
        command.downgrade(config, "0003_features")
    assert exc.value.code == 1
    with database.engine.connect() as conn:
        assert MigrationContext.configure(conn).get_current_revision() == "0012_security"


AUTH = "/api/v1/auth"
HTTPS = "https://testserver"
LOGIN_HEADER = {"X-QX-CSRF": "login"}


def make_account(
    db: Database, tenant: UUID, username: str = "operator", role: Role = "operator"
) -> dict[str, str]:
    from app.repositories.auth import Accounts
    from app.schemas.auth import Login
    from app.services.auth import provision

    data = {"tenant_id": str(tenant), "username": username, "password": secrets.token_urlsafe(32)}
    provision(Accounts(db), Login.model_validate(data), role)
    return data


@contextmanager
def signed_in(app: FastAPI, data: dict[str, str]) -> Iterator[TestClient]:
    with TestClient(app, base_url=HTTPS) as client:
        result = client.post(AUTH + "/login", json=data, headers=LOGIN_HEADER)
        assert result.status_code == 200
        client.headers["X-QX-CSRF"] = result.json()["csrf_token"]
        yield client


def test_sessions(
    postgres_settings: BackendSettings,
    database: Database,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from uuid import uuid4

    from app.core.security import COOKIE

    for key, value in settings_environment(postgres_settings).items():
        monkeypatch.setenv(key, value)
    command.upgrade(Config("alembic.ini"), "head")
    account = make_account(database, uuid4())
    app = create_app(postgres_settings)
    login = AUTH + "/login"
    with TestClient(app, base_url=HTTPS) as client:
        assert client.post(login, json=account).status_code == 422
        assert (
            client.post(
                login, json=account, headers={**LOGIN_HEADER, "Sec-Fetch-Site": "cross-site"}
            ).status_code
            == 403
        )
        for wrong in (
            {"password": secrets.token_urlsafe(32)},
            {"tenant_id": str(uuid4())},
            {"username": "absent"},
        ):
            assert (
                client.post(login, json={**account, **wrong}, headers=LOGIN_HEADER).status_code
                == 401
            )
        response = client.post(login, json=account, headers=LOGIN_HEADER)
        assert response.status_code == 200
        cookie = response.headers["set-cookie"].lower()
        assert all(
            v in cookie
            for v in ["secure", "httponly", "samesite=strict", "path=/", "max-age=28800"]
        )
        assert "domain=" not in cookie
        token = client.cookies[COOKIE]
        user = response.json()
        assert user["tenant_id"] == account["tenant_id"] and "password" not in response.text
        assert client.get(AUTH + "/me").json() == user
        discovery = client.get("/api/v1/solvers")
        assert discovery.status_code == 200
        assert "no-store" in discovery.headers["cache-control"]
        assert [r["id"] for r in discovery.json()] == [
            "braket",
            "braket-mock",
            "exact-enumeration",
            "ortools-cp-sat",
            "pennylane-qaoa",
        ]
        assert [row["available"] for row in discovery.json()] == [False, True, True, True, True]
        assert "no-store" in client.get(AUTH + "/me").headers["cache-control"]
        assert client.post(AUTH + "/logout").status_code == 422
        assert client.post(AUTH + "/logout", headers=LOGIN_HEADER).status_code == 403
        assert (
            client.post(
                "/api/v1/compiler/parse", headers=LOGIN_HEADER, json={"text": "help"}
            ).status_code
            == 403
        )
        headers = {"X-QX-CSRF": user["csrf_token"]}
        assert (
            client.post(
                "/api/v1/compiler/parse", headers=headers, json={"text": "help"}
            ).status_code
            == 200
        )
        assert client.post(AUTH + "/logout", headers=headers).status_code == 204
        assert COOKIE not in client.cookies
        assert client.get(AUTH + "/me", headers={"Cookie": f"{COOKIE}={token}"}).status_code == 401
    with signed_in(app, account) as client:
        with database.engine.begin() as conn:
            conn.execute(
                text("UPDATE qx_sessions SET expires_at=now() WHERE tenant_id=:tenant"),
                {"tenant": account["tenant_id"]},
            )
        assert client.get(AUTH + "/me").status_code == 401
    with signed_in(app, account) as client:
        with database.engine.begin() as conn:
            conn.execute(
                text("UPDATE qx_accounts SET active=false WHERE tenant_id=:tenant"),
                {"tenant": account["tenant_id"]},
            )
        assert client.get(AUTH + "/me").status_code == 401
        assert client.post(login, json=account, headers=LOGIN_HEADER).status_code == 401
    logs = capsys.readouterr().err
    assert account["password"] not in logs and token not in logs and user["csrf_token"] not in logs


def test_provision_and_login(
    postgres_settings: BackendSettings,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from uuid import uuid4

    from app import provision
    from app.core.security import COOKIE

    for key, value in settings_environment(postgres_settings).items():
        monkeypatch.setenv(key, value)
    command.upgrade(Config("alembic.ini"), "head")
    tenant = str(uuid4())
    secret = secrets.token_urlsafe(32)
    monkeypatch.setattr(sys, "argv", ["provision", "--tenant-id", tenant, "--username", "operator"])
    monkeypatch.setattr(provision, "getpass", lambda prompt: secret)
    provision.main()
    user_id = capsys.readouterr().out.strip().splitlines()[-1]
    with pytest.raises(SystemExit):
        provision.main()
    assert secret not in capsys.readouterr().err
    data = {"tenant_id": tenant, "username": "operator", "password": secret}
    app = create_app(postgres_settings)
    with signed_in(app, data) as client:
        assert client.get(AUTH + "/me").json()["user_id"] == user_id
        assert client.get(AUTH + "/me").json()["role"] == "viewer"
        old = client.cookies[COOKIE]
        altered = uuid4().hex + old[32:]
        assert (
            client.get(AUTH + "/me", headers={"Cookie": f"{COOKIE}={altered}"}).status_code == 401
        )
        result = client.post(AUTH + "/login", headers=LOGIN_HEADER, json=data)
        assert result.status_code == 200 and client.cookies[COOKIE] != old
        assert client.post(AUTH + "/logout").status_code == 403


def test_review_gate(
    postgres_settings: BackendSettings, database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    from uuid import uuid4

    from app.compiler.confirmation import ConfirmationRequired, require_confirmed
    from app.repositories.problems import Problems
    from app.services.problems import ProblemService

    for key, value in settings_environment(postgres_settings).items():
        monkeypatch.setenv(key, value)
    command.upgrade(Config("alembic.ini"), "head")
    tenant = uuid4()
    app = create_app(postgres_settings)
    credentials = make_account(database, tenant)
    peer = make_account(database, tenant, "peer")
    outsider = make_account(database, uuid4())
    endpoint = "/api/v1/compiler/confirm"
    source = {
        "text": "Minimize 4 workers; workers integer from 0 to 10; workers >= 3",
        "placement": json.loads(Path("examples/placement.json").read_text()),
        "policy": {"time_limit_seconds": 20, "budget": 0, "currency": "USD"},
    }
    with signed_in(app, credentials) as client:
        user = UUID(client.get(AUTH + "/me").json()["user_id"])
        draft = client.post("/api/v1/compiler/parse", json=source).json()
        assert draft["confirmation_required"] and draft["problem"]["schema_version"] == "1.1.0"
        doc = draft["problem"]
        stored = client.post("/api/v1/problems", json=doc).json()
        pid = UUID(stored["problem_id"])
        body = {"problem_id": str(pid), "reviewed_problem": doc, "confirmed": True}
        with database.session() as db, pytest.raises(ConfirmationRequired):
            require_confirmed(ProblemService(Problems(db, tenant)), user, pid)
        for invalid in [False, 1, "true", None]:
            assert client.post(endpoint, json={**body, "confirmed": invalid}).status_code == 422
        assert client.post(endpoint, json={**body, "user_id": str(user)}).status_code == 422
        changed = {**doc, "policy": {**doc["policy"], "budget": 40}}
        assert client.post(endpoint, json={**body, "reviewed_problem": changed}).status_code == 409
        receipt = client.post(endpoint, json=body)
        assert receipt.status_code == 200 and receipt.json()["user_id"] == str(user)
        assert client.post(endpoint, json=body).json() == receipt.json()
    with signed_in(app, outsider) as client:
        assert client.post(endpoint, json=body).status_code == 404
    with signed_in(app, peer) as client:
        peer_id = UUID(client.get(AUTH + "/me").json()["user_id"])
        with database.session() as db:
            service = ProblemService(Problems(db, tenant))
            assert require_confirmed(service, user, pid).problem_id == pid
            with pytest.raises(ConfirmationRequired):
                require_confirmed(service, peer_id, pid)
    with database.engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE qx_problems SET document=jsonb_set(document,"
                "'{placement,resources,0,cpu_millicores}', '99') WHERE id=:id AND tenant_id=:tenant"
            ),
            {"id": pid, "tenant": tenant},
        )
    with database.session() as db, pytest.raises(ConfirmationRequired):
        require_confirmed(ProblemService(Problems(db, tenant)), user, pid)


def complete(
    app: FastAPI, client: TestClient, response: httpx2.Response, status: str = "COMPLETED"
) -> httpx2.Response:
    from app.worker import once

    assert response.status_code == 202
    ticket = response.json()
    assert ticket["status"] == "QUEUED" and ticket["execution_id"] is None
    assert once(app.state.dependencies)
    job = client.get(response.headers["location"]).json()
    assert job["status"] == status and job["attempts"] == 1
    execution = client.get("/api/v1/executions/" + job["execution_id"])
    assert execution.status_code == 200
    return execution


def test_classical_api(
    postgres_settings: BackendSettings, database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    from unittest.mock import Mock
    from uuid import uuid4

    from app.schemas.executions import Outcome
    from app.solvers.classical import CpSat

    for key, value in settings_environment(postgres_settings).items():
        monkeypatch.setenv(key, value)
    command.upgrade(Config("alembic.ini"), "head")
    tenant = uuid4()
    owner = make_account(database, tenant)
    peer = make_account(database, tenant, "peer")
    outsider = make_account(database, uuid4())
    app = create_app(postgres_settings)
    compute = "/api/v1/compute/classical"
    confirm = "/api/v1/compiler/confirm"
    with signed_in(app, owner) as client:
        doc = json.loads(Path("examples/classical-feasible.json").read_text())
        pid = client.post("/api/v1/problems", json=doc).json()["problem_id"]
        body = {"problem_id": pid}
        assert client.post(compute, json=body).status_code == 409
        receipt = client.post(
            confirm, json={**body, "reviewed_problem": doc, "confirmed": True}
        ).json()
        assert client.post(compute, json=body, headers={"X-QX-CSRF": "invalid"}).status_code == 403
        assert client.post(compute, json={**body, "budget": 999}).status_code == 422
        for solver in ("ortools-cp-sat", "exact-enumeration"):
            response = client.post(compute, json={**body, "solver_id": solver})
            record = complete(app, client, response).json()
            assert record["solver_id"] == solver and record["solver_version"]
            assert record["problem_digest"] == receipt["digest"]
            assert record["backend_id"] == "local.cpu" and record["elapsed_seconds"] >= 0
            assert record["verified"] and record["result"]["status"] == "OPTIMAL"
            assert record["result"]["objective"] == 4
            path = "/api/v1/executions/" + record["execution_id"]
            assert client.get(path).json() == record
        for filename, expected in (("cloud-problem", 422), ("classical-infeasible", 202)):
            other = json.loads(Path(f"examples/{filename}.json").read_text())
            key = client.post("/api/v1/problems", json=other).json()["problem_id"]
            assert (
                client.post(
                    confirm, json={"problem_id": key, "reviewed_problem": other, "confirmed": True}
                ).status_code
                == 200
            )
            response = client.post(compute, json={"problem_id": key})
            assert response.status_code == expected
            if expected == 202:
                response = complete(app, client, response)
                assert response.json()["result"]["status"] == "INFEASIBLE"
                assert not response.json()["verified"]
        from app.services.classical import _slots

        with _slots, _slots:
            from app.worker import once

            busy = client.post(compute, json=body)
            assert busy.status_code == 202 and once(app.state.dependencies)
            state = client.get(busy.headers["location"]).json()
            assert state["status"] == "FAILED" and state["attempts"] == 3
        monkeypatch.setattr(
            CpSat, "solve", Mock(return_value=Outcome(status="OPTIMAL", assignment={}, objective=0))
        )
        rejected = complete(app, client, client.post(compute, json=body), "FAILED").json()
        assert not rejected["verified"] and rejected["result"]["status"] == "ERROR"
        assert rejected["result"]["assignment"] is None
        monkeypatch.setattr(CpSat, "solve", Mock(side_effect=RuntimeError("private")))
        failure = complete(app, client, client.post(compute, json=body), "FAILED")
        assert failure.json()["result"]["status"] == "ERROR" and "private" not in failure.text
    with signed_in(create_app(postgres_settings), owner) as client:
        assert client.get(path).json() == record
    with signed_in(app, peer) as client:
        assert client.get(path).status_code == 404
        assert client.post(compute, json=body).status_code == 409
    with signed_in(app, outsider) as client:
        assert client.get(path).status_code == 404
        assert client.post(compute, json=body).status_code == 404


def test_quantum_api(
    postgres_settings: BackendSettings, database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    from uuid import uuid4

    for key, value in settings_environment(postgres_settings).items():
        monkeypatch.setenv(key, value)
    command.upgrade(Config("alembic.ini"), "head")
    tenant = uuid4()
    owner = make_account(database, tenant)
    peer = make_account(database, tenant, "peer")
    outsider = make_account(database, uuid4())
    app = create_app(postgres_settings)
    compute = "/api/v1/compute/quantum"
    confirm = "/api/v1/compiler/confirm"
    with signed_in(app, owner) as client:
        devices = client.get("/api/v1/quantum/devices").json()
        assert {d["mode"]: d["available"] for d in devices} == {
            "mock": True,
            "qpu": False,
            "simulator": True,
        }
        doc = json.loads(Path("examples/max-cut.json").read_text())
        pid = client.post("/api/v1/problems", json=doc).json()["problem_id"]
        body = {"problem_id": pid}
        assert client.post(compute, json=body).status_code == 409
        receipt = client.post(
            confirm, json={**body, "reviewed_problem": doc, "confirmed": True}
        ).json()
        assert client.post(compute, json=body, headers={"X-QX-CSRF": "invalid"}).status_code == 403
        assert client.post(compute, json={**body, "solver_id": "braket"}).status_code == 503
        assert client.post(compute, json={**body, "options": {"qubits": 4}}).status_code == 422
        for solver, mode in (("pennylane-qaoa", "simulator"), ("braket-mock", "mock")):
            response = client.post(compute, json={**body, "solver_id": solver})
            record = complete(app, client, response).json()
            assert record["problem_digest"] == receipt["digest"]
            assert record["quantum"]["mode"] == mode
            assert record["quantum"]["baseline"]["optimum"] == 5
            assert record["verified"] and record["result"]["status"] == "FEASIBLE"
            assert record["result"]["objective"] == 5
            path = "/api/v1/executions/" + record["execution_id"]
            assert client.get(path).json() == record
    with signed_in(app, peer) as client:
        assert client.get(path).status_code == 404
        assert client.post(compute, json=body).status_code == 409
    with signed_in(app, outsider) as client:
        assert client.get(path).status_code == 404
        assert client.post(compute, json=body).status_code == 404


def test_router_and_benchmarks(
    postgres_settings: BackendSettings, database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    from uuid import uuid4

    from app.repositories.executions import Executions
    from app.repositories.routing import Evidence
    from app.routing import cli
    from app.routing.benchmarks import benchmark
    from app.routing.learning import MIN_GROUPS, retrain, retrain_shared, supported

    for key, value in settings_environment(postgres_settings).items():
        monkeypatch.setenv(key, value)
    command.upgrade(Config("alembic.ini"), "head")
    tenant = uuid4()
    owner = make_account(database, tenant)
    peer = make_account(database, tenant, "peer")
    outsider = make_account(database, uuid4())
    app = create_app(postgres_settings)
    registry = app.state.dependencies.solvers
    endpoint = "/api/v1/router/decide"
    with signed_in(app, owner) as client:
        uid = UUID(client.get(AUTH + "/me").json()["user_id"])
        repo = Executions(database, tenant, uid)
        store = Evidence(repo)
        for i in range(MIN_GROUPS):
            doc = json.loads(Path("examples/classical-feasible.json").read_text())
            doc["placement"]["resources"][0]["cpu_millicores"] += i * 20
            pid = client.post("/api/v1/problems", json=doc).json()["problem_id"]
            body = {"problem_id": pid}
            if not i:
                assert client.post(endpoint, json=body).status_code == 409
                assert (
                    client.post(endpoint, json=body, headers={"X-QX-CSRF": "bad"}).status_code
                    == 403
                )
                assert (
                    client.post(endpoint, json={**body, "tenant_id": str(tenant)}).status_code
                    == 422
                )
            receipt = client.post(
                "/api/v1/compiler/confirm",
                json={**body, "reviewed_problem": doc, "confirmed": True},
            ).json()
            if not i:
                response = client.post(endpoint, json=body)
                assert response.status_code == 200
                result = response.json()
                assert result["strategy"] == "rule_based" and not result["quantum_suitable"]
                assert result["selected"]["solver_id"] == "ortools-cp-sat"
                assert result["alternatives"][0]["solver_id"] == "exact-enumeration"
                assert result["selected"]["prediction"]["runtime_seconds"] is None
                assert result["problem_digest"] == receipt["digest"]
                assert store.observations() == [] and retrain(store) is None
            rows = benchmark(repo, registry, UUID(pid))
            assert len(rows) == 2 and all(row.verified and row.objective == 4 for row in rows)
        assert len(store.observations()) == 2 * MIN_GROUPS
        model = retrain(store)
        assert model and store.latest() == model
        decision = client.post(endpoint, json=body).json()
        if model.model_score > model.baseline_score and supported(
            rows[0].features, model.minimum, model.maximum
        ):
            assert decision["strategy"] == "lightgbm"
            assert decision["model_version"] == str(model.version)
        else:
            assert decision["strategy"] == "rule_based"
        with monkeypatch.context() as patch:
            patch.setattr(cli, "getpass", lambda: owner["password"])
            patch.setattr(cli, "create_app", lambda: create_app(postgres_settings))
            args = ["qx-router", "--tenant", str(tenant), "--username", owner["username"]]
            patch.setattr(sys, "argv", [*args, "--benchmark", pid])
            cli.main()
            assert len(store.observations()) == 2 * MIN_GROUPS + 2
            patch.setattr(sys, "argv", [*args, "--retrain"])
            cli.main()
        newer = store.latest()
        assert newer and newer.version != model.version and store.latest() == newer
        for enabled in (False, True):
            graph = json.loads(Path("examples/max-cut.json").read_text())
            graph["policy"]["allow_quantum"] = enabled
            graph_id = client.post("/api/v1/problems", json=graph).json()["problem_id"]
            graph_body = {"problem_id": graph_id}
            assert (
                client.post(
                    "/api/v1/compiler/confirm",
                    json={**graph_body, "reviewed_problem": graph, "confirmed": True},
                ).status_code
                == 200
            )
            route = client.post(endpoint, json=graph_body).json()
            assert route["quantum_suitable"] is enabled
            if enabled:
                assert route["selected"]["solver_id"] == "pennylane-qaoa"
                linked = {
                    **graph_body,
                    "solver_id": "pennylane-qaoa",
                    "decision_id": route["decision_id"],
                }
                assert (
                    client.post(
                        "/api/v1/jobs", json={**linked, "options": {"shots": 1}}
                    ).status_code
                    == 409
                )
                accepted = client.post("/api/v1/jobs", json=linked)
                actual = complete(app, client, accepted).json()
                snapshot = client.get("/api/v1/experiments/" + accepted.json()["job_id"]).json()
                assert snapshot["quantum_options"] == actual["quantum"]["options"]
                assert snapshot["execution"] == actual
                measured = benchmark(repo, registry, UUID(graph_id))
                assert len(measured) == 1 and measured[0].backend_id == "pennylane.default-qubit"
            else:
                assert route["selected"] is None
    for account, status in ((peer, 409), (outsider, 404)):
        with signed_in(app, account) as client:
            assert client.post(endpoint, json=body).status_code == status
            me = client.get(AUTH + "/me").json()
            other = Evidence(Executions(database, UUID(me["tenant_id"]), UUID(me["user_id"])))
            assert other.latest() is None and other.observations() == []
    recipient = other.repo
    target = [str(recipient.tenant_id), str(recipient.user_id)]
    with pytest.raises(PermissionError):
        retrain_shared(other, tenant, uid)
    with pytest.raises(PermissionError):
        store.consent(tenant, uuid4(), allow=True)

    def invoke(login: dict[str, str], action: str, ids: list[str]) -> None:
        with monkeypatch.context() as patch:
            patch.setattr(cli, "getpass", lambda: login["password"])
            patch.setattr(cli, "create_app", lambda: create_app(postgres_settings))
            patch.setattr(
                sys,
                "argv",
                [
                    "qx-router",
                    "--tenant",
                    login["tenant_id"],
                    "--username",
                    login["username"],
                    action,
                    *ids,
                ],
            )
            cli.main()

    invoke(owner, "--grant-learning", target)
    with pytest.raises(PermissionError):
        retrain_shared(other, tenant, uuid4())
    invoke(outsider, "--retrain-with", [str(tenant), str(uid)])
    shared = other.latest()
    assert shared and shared.grant and shared.grant.user_id == uid
    assert other.observations() == []
    with signed_in(app, outsider) as client:
        assert client.get("/api/v1/experiments").json() == []
        assert client.get("/api/v1/analytics/benchmarks").json() == []
    invoke(owner, "--revoke-learning", target)
    assert other.latest() is None
    with pytest.raises(SystemExit):
        invoke(outsider, "--retrain-with", [str(tenant), str(uid)])
    invoke(owner, "--grant-learning", target)
    assert other.latest() is None
    assert store.latest() == newer


def test_jobs_api(
    postgres_settings: BackendSettings, database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    from datetime import timedelta
    from unittest.mock import Mock
    from uuid import uuid4

    from app.repositories import jobs
    from app.repositories.executions import Executions
    from app.schemas.jobs import Ticket
    from app.services.jobs import process
    from app.worker import once

    for name, value in settings_environment(postgres_settings).items():
        monkeypatch.setenv(name, value)
    command.upgrade(Config("alembic.ini"), "head")
    tenant = uuid4()
    owner = make_account(database, tenant)
    peer = make_account(database, tenant, "peer")
    outsider = make_account(database, uuid4())
    app = create_app(postgres_settings)
    deps = app.state.dependencies
    path = "/api/v1/jobs"
    with signed_in(app, owner) as client:
        user = UUID(client.get(AUTH + "/me").json()["user_id"])
        repo = jobs.Jobs(Executions(database, tenant, user))
        doc = json.loads(Path("examples/classical-feasible.json").read_text())
        pid = client.post("/api/v1/problems", json=doc).json()["problem_id"]
        review = {"problem_id": pid, "reviewed_problem": doc, "confirmed": True}
        assert client.post("/api/v1/compiler/confirm", json=review).status_code == 200
        body = {"problem_id": pid, "solver_id": "ortools-cp-sat"}
        header = {"Idempotency-Key": "same-key"}
        assert client.post(path, json={**body, "tenant_id": str(tenant)}).status_code == 422
        assert (
            client.post(path, json=body, headers={"Idempotency-Key": "bad key"}).status_code == 422
        )
        with monkeypatch.context() as patch:
            patch.setattr(deps.queue, "publish", Mock(side_effect=ConnectionError("secret")))
            failure = client.post(path, json=body, headers=header)
            assert failure.status_code == 503 and "secret" not in failure.text
        response = client.post(path, json=body, headers=header)
        location = response.headers["location"]
        assert response.status_code == 202
        assert (
            client.post("/api/v1/compute/classical", json=body, headers=header).json()
            == response.json()
        )
        assert (
            client.post(
                path, json={**body, "solver_id": "exact-enumeration"}, headers=header
            ).status_code
            == 409
        )
        assert client.get(path).json() == [response.json()]
        assert client.post(location + "/cancel", headers={"X-QX-CSRF": "bad"}).status_code == 403
        assert client.post(location + "/cancel").json()["status"] == "CANCELLED"
        assert client.post(location + "/cancel").json()["status"] == "CANCELLED"
        assert once(deps) and not once(deps)
        assert client.get(location).json()["execution_id"] is None
        running = client.post(path, json=body)
        job_id = UUID(running.json()["job_id"])
        from concurrent.futures import ThreadPoolExecutor

        with ThreadPoolExecutor(max_workers=2) as pool:
            claims = list(pool.map(repo.claim, [job_id, job_id]))
        assert sum(claim is not None for claim in claims) == 1
        assert client.get(running.headers["location"]).json()["status"] == "RUNNING"
        assert client.post(running.headers["location"] + "/cancel").json()["status"] == "CANCELLED"
        repo.finish(job_id, None)
        assert repo.get(job_id).status == "CANCELLED" and once(deps)
        stale = client.post(path, json=body)
        stale_id = UUID(stale.json()["job_id"])
        assert repo.claim(stale_id)
        queued = client.post(path, json=body)
        with monkeypatch.context() as patch:
            later = jobs.now() + timedelta(hours=2)
            patch.setattr(jobs, "now", lambda: later)
            assert client.get(stale.headers["location"]).json()["status"] == "TIMEOUT"
            assert client.get(queued.headers["location"]).json()["status"] == "TIMEOUT"
        assert once(deps) and once(deps)
        done = client.post(path, json=body)
        complete(app, client, done)
        ticket = Ticket(tenant_id=tenant, user_id=user, job_id=UUID(done.json()["job_id"]))
        process(deps, ticket)
        assert repo.get(ticket.job_id).attempts == 1
        assert client.post(done.headers["location"] + "/cancel").status_code == 409
        assert len(client.get(path + "?limit=1&offset=1").json()) == 1
    for other in (peer, outsider):
        with signed_in(app, other) as client:
            assert client.get(path).json() == []
            assert client.get(location).status_code == 404
            assert client.post(location + "/cancel").status_code == 404


def test_paid_job_lost_response(
    postgres_settings: BackendSettings, database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    from unittest.mock import Mock
    from uuid import uuid4

    from app.quantum import braket
    from app.schemas.jobs import Ticket
    from app.services.jobs import process
    from app.worker import once

    for name, value in settings_environment(postgres_settings).items():
        monkeypatch.setenv(name, value)
    command.upgrade(Config("alembic.ini"), "head")
    tenant = uuid4()
    owner = make_account(database, tenant, role="admin")
    config = BackendSettings.model_validate(
        {
            **postgres_settings.model_dump(),
            "braket_enabled": True,
            "braket_device_arn": "arn:aws:braket:us-west-2::device/qpu/example/test",
            "braket_bucket": "example",
            "braket_task_microusd": 100000,
            "braket_shot_microusd": 1000,
            "braket_cap_microusd": 102000,
        }
    )
    app = create_app(config)
    api = Mock()
    api.get_device.return_value = {"deviceType": "QPU", "deviceStatus": "ONLINE"}
    monkeypatch.setattr(braket, "client", Mock(return_value=api))
    with signed_in(app, owner) as client:
        doc = json.loads(Path("examples/max-cut.json").read_text())
        doc["policy"].update(allow_qpu=True, budget=1)
        pid = client.post("/api/v1/problems", json=doc).json()["problem_id"]
        assert (
            client.post(
                "/api/v1/compiler/confirm",
                json={"problem_id": pid, "reviewed_problem": doc, "confirmed": True},
            ).status_code
            == 200
        )
        path = "/api/v1/jobs"
        options = {"allow_paid": True, "max_cost_usd": 0.102, "shots": 2, "evaluations": 1}
        body = {"problem_id": pid, "solver_id": "braket", "options": options}
        header = {"Idempotency-Key": "paid-request"}
        assert client.post(path, json=body).status_code == 422
        assert (
            client.post(
                path, json={**body, "options": {**options, "shots": 3}}, headers=header
            ).status_code
            == 403
        )
        accepted = client.post(path, json=body, headers=header)
        assert client.post(path, json=body, headers=header).status_code == 202
        assert (
            client.post(
                path, json=body, headers={"Idempotency-Key": "second-paid-request"}
            ).status_code
            == 429
        )
        assert accepted.status_code == 202
        api.get_device.assert_not_called()
        job_id = accepted.json()["job_id"]

        cancellation = []

        def lose_response(**kwargs: object) -> None:
            cancellation.append(client.post(accepted.headers["location"] + "/cancel").status_code)
            raise ConnectionError("provider response lost")

        api.create_quantum_task.side_effect = lose_response
        assert once(app.state.dependencies)
        replay = client.post("/api/v1/compute/quantum", json=body, headers=header).json()
        assert replay["status"] == "FAILED" and replay["job_id"] == job_id
        uid = UUID(client.get(AUTH + "/me").json()["user_id"])
        process(app.state.dependencies, Ticket(job_id=UUID(job_id), tenant_id=tenant, user_id=uid))
        assert cancellation == [409]
        api.create_quantum_task.assert_called_once()
        assert api.create_quantum_task.call_args.kwargs["clientToken"] == job_id
        assert not once(app.state.dependencies)


def test_evaluation_api(
    postgres_settings: BackendSettings, database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    from uuid import uuid4

    from app.repositories.executions import Executions
    from app.schemas.executions import Outcome
    from app.services import evaluations
    from app.worker import once

    for name, value in settings_environment(postgres_settings).items():
        monkeypatch.setenv(name, value)
    command.upgrade(Config("alembic.ini"), "head")
    tenant = uuid4()
    owner = make_account(database, tenant)
    peer = make_account(database, tenant, "peer")
    outsider = make_account(database, uuid4())
    app = create_app(postgres_settings)
    endpoint = "/api/v1/evaluations"
    with TestClient(app, base_url=HTTPS) as anon:
        assert (
            anon.post(
                endpoint,
                json={"problem_id": str(uuid4()), "candidates": [{"assignment": {}}]},
                headers=LOGIN_HEADER,
            ).status_code
            == 401
        )
    with signed_in(app, owner) as client:
        for filename, engine, score in (
            ("classical-feasible", "classical", 4),
            ("max-cut", "quantum", 5),
        ):
            doc = json.loads(Path(f"examples/{filename}.json").read_text())
            pid = client.post("/api/v1/problems", json=doc).json()["problem_id"]
            body = {"problem_id": pid, "candidates": [{"assignment": {}}]}
            assert client.post(endpoint, json=body).status_code == 409
            receipt = client.post(
                "/api/v1/compiler/confirm",
                json={"problem_id": pid, "confirmed": True, "reviewed_problem": doc},
            ).json()
            assert (
                client.post(endpoint, json=body, headers={"X-QX-CSRF": "invalid"}).status_code
                == 403
            )
            assert client.post(endpoint, json={**body, "tenant_id": str(tenant)}).status_code == 422
            assert client.post(endpoint, json=body).json()["best_objective"] is None
            run = complete(
                app, client, client.post("/api/v1/compute/" + engine, json={"problem_id": pid})
            ).json()
            ref = {"execution_id": run["execution_id"]}
            request = {
                "problem_id": pid,
                "candidates": [
                    ref,
                    {
                        "assignment": run["result"]["assignment"],
                        "status": "OPTIMAL",
                        "objective": -123,
                    },
                ],
            }
            reply = client.post(endpoint, json=request)
            assert reply.status_code == 200
            result = reply.json()
            assert result["problem_digest"] == receipt["digest"]
            assert result["best_objective"] == score
            stored, lie = result["candidates"]
            assert stored["execution_id"] == run["execution_id"] and stored["proven_optimal"]
            assert (
                lie["violations"] == ["objective_mismatch"] and lie["recomputed_objective"] == score
            )
            assert not once(app.state.dependencies)
            if engine == "classical":
                previous = ref
            else:
                assert (
                    client.post(endpoint, json={**body, "candidates": [previous]}).status_code
                    == 409
                )
        repo = Executions(database, tenant, UUID(client.get(AUTH + "/me").json()["user_id"]))
        key = UUID(run["execution_id"])
        execution = repo.get(key)
        assert execution
        with monkeypatch.context() as patch:
            invalid = execution.model_copy(
                update={
                    "verified": True,
                    "result": Outcome(status="OPTIMAL", assignment={"a": "0"}, objective=999),
                }
            )
            patch.setattr(Executions, "for_evaluation", lambda self, keys: {key: invalid})
            rejected = client.post(endpoint, json=request).json()["candidates"][0]
            assert not rejected["feasible"] and not rejected["proven_optimal"]
            absent = execution.model_copy(update={"result": Outcome(status="TIMEOUT")})
            patch.setattr(Executions, "for_evaluation", lambda self, keys: {key: absent})
            assert client.post(endpoint, json=request).json()["candidates"][0]["violations"] == [
                "no_assignment"
            ]
            stale = execution.model_copy(update={"problem_digest": "different"})
            patch.setattr(Executions, "for_evaluation", lambda self, keys: {key: stale})
            assert client.post(endpoint, json=request).status_code == 409
        with monkeypatch.context() as patch:
            patch.setattr(evaluations, "compare", lambda *args: raise_timeout())
            assert client.post(endpoint, json=request).status_code == 503
    with signed_in(app, peer) as client:
        assert (
            client.post(
                "/api/v1/compiler/confirm",
                json={"problem_id": pid, "confirmed": True, "reviewed_problem": doc},
            ).status_code
            == 200
        )
        assert client.post(endpoint, json=request).status_code == 404
    with signed_in(app, outsider) as client:
        assert client.post(endpoint, json=request).status_code == 404


def raise_timeout() -> None:
    raise TimeoutError


def test_experiment_history(
    postgres_settings: BackendSettings, database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    from unittest.mock import Mock
    from uuid import uuid4

    from app.repositories.executions import Executions
    from app.routing.benchmarks import benchmark
    from app.solvers.classical import CpSat
    from app.worker import once

    for name, value in settings_environment(postgres_settings).items():
        monkeypatch.setenv(name, value)
    command.upgrade(Config("alembic.ini"), "head")
    tenant = uuid4()
    owner = make_account(database, tenant)
    peer = make_account(database, tenant, "peer")
    outsider = make_account(database, uuid4())
    app = create_app(postgres_settings)
    history = "/api/v1/experiments"
    routing = "/api/v1/analytics/routing"
    measurements = "/api/v1/analytics/benchmarks"
    with signed_in(app, owner) as client:
        user = UUID(client.get(AUTH + "/me").json()["user_id"])
        for path in (history, routing, measurements):
            assert client.get(path).json() == []
        assert client.get(history + "?limit=101").status_code == 422
        doc = json.loads(Path("examples/classical-feasible.json").read_text())
        pid = client.post("/api/v1/problems", json=doc).json()["problem_id"]
        review = {"problem_id": pid, "confirmed": True, "reviewed_problem": doc}
        assert client.post("/api/v1/compiler/confirm", json=review).status_code == 200
        choice = client.post("/api/v1/router/decide", json={"problem_id": pid}).json()
        key = choice["decision_id"]
        assert client.get(history + "/" + key).json()["decision"] == choice
        assert client.get(routing).json()[0]["linked_jobs"] == 0
        body = {"problem_id": pid, "decision_id": key, "solver_id": "ortools-cp-sat"}
        submit = "/api/v1/jobs"
        assert client.post(submit, json={**body, "decision_id": str(uuid4())}).status_code == 404
        headers = {"Idempotency-Key": "experiment-one"}
        response = client.post(submit, json=body, headers=headers)
        job = response.json()["job_id"]
        assert client.get(history + "/" + job).json()["execution"] is None
        result = complete(app, client, response).json()
        assert client.post(submit, json=body, headers=headers).json()["job_id"] == job
        assert (
            client.post(submit, json={**body, "decision_id": None}, headers=headers).status_code
            == 409
        )
        detail = client.get(history + "/" + job).json()
        assert detail["execution"] == result and detail["decision"] == choice
        assert detail["job"]["status"] == "COMPLETED" and detail["job"]["decision_id"] == key
        assert len(client.get(history).json()) == 2
        with monkeypatch.context() as patch:
            patch.setattr(CpSat, "solve", Mock(side_effect=RuntimeError("private exception")))
            failure = client.post(submit, json=body)
            complete(app, client, failure, "FAILED")
            failed = client.get(history + "/" + failure.json()["job_id"])
            assert (
                failed.json()["job"]["reason"] == "solver_failure"
                and "private exception" not in failed.text
            )
        other = client.post(submit, json={**body, "solver_id": "exact-enumeration"})
        assert client.post(other.headers["location"] + "/cancel").status_code == 200 and once(
            app.state.dependencies
        )
        metrics = client.get(routing).json()[0]
        assert (
            metrics["decisions"] == 1
            and metrics["linked_jobs"] == 3
            and metrics["selected_jobs"] == 2
        )
        assert metrics["completed"] == metrics["failed"] == metrics["cancelled"] == 1
        assert metrics["runtime_pairs"] == 0 and metrics["runtime_mae_seconds"] is None
        rows = benchmark(
            Executions(database, tenant, user), app.state.dependencies.solvers, UUID(pid)
        )
        benchmarks = client.get(measurements).json()
        assert len(benchmarks) == 2
        for group in benchmarks:
            assert group["observations"] == group["verified"] == 1
            assert group["mean_runtime_seconds"] == next(
                r.runtime_seconds for r in rows if r.solver_id == group["solver_id"]
            )
        page = client.get(history + "?kind=benchmark&offset=1&limit=1").json()
        assert len(page) == 1
        record = client.get(history + "/" + page[0]["experiment_id"]).json()
        assert record["benchmark"]["batch"] == str(rows[0].batch)
        assert record["execution"]["execution_id"] == record["experiment_id"]
        assert client.get(history + "?problem_id=" + str(uuid4())).json() == []
        assert len(client.get(history + "?problem_id=" + pid).json()) == 6

        # Synthetic forecast fixture only. Compare to an actual worker execution.
        from app.repositories.experiments import Memory
        from app.schemas.quantum import Options
        from app.schemas.routing import Decision

        synthetic = Decision.model_validate_json(json.dumps(choice))
        assert synthetic.selected
        for same_version in (True, False):
            pick = synthetic.selected
            forecast = pick.prediction.model_copy(update={"runtime_seconds": 0.123})
            offer = pick.model_copy(
                update={
                    "prediction": forecast,
                    "solver_version": pick.solver_version if same_version else "other",
                }
            )
            trial = synthetic.model_copy(
                update={
                    "decision_id": uuid4(),
                    "selected": offer,
                    "strategy": "lightgbm",
                    "model_version": uuid4(),
                }
            )
            Memory(Executions(database, tenant, user)).remember(trial, Options())
            job_response = client.post(submit, json={**body, "decision_id": str(trial.decision_id)})
            actual = complete(app, client, job_response).json()
            group = next(
                g
                for g in client.get(routing).json()
                if g["model_version"] == str(trial.model_version)
            )
            if same_version:
                assert group["runtime_pairs"] == 1
                assert group["runtime_mae_seconds"] == pytest.approx(
                    abs(actual["elapsed_seconds"] - 0.123)
                )
            else:
                assert group["runtime_pairs"] == 0 and group["runtime_mae_seconds"] is None

        second = client.post("/api/v1/problems", json=doc).json()["problem_id"]
        client.post("/api/v1/compiler/confirm", json={**review, "problem_id": second})
        assert client.post(submit, json={**body, "problem_id": second}).status_code == 409
    with signed_in(create_app(postgres_settings), owner) as client:
        assert client.get(history + "/" + job).json() == detail
    for account in (peer, outsider):
        with signed_in(app, account) as client:
            for path in (history, routing, measurements):
                assert client.get(path).json() == []
            for identifier in (key, job, record["experiment_id"]):
                assert client.get(history + "/" + identifier).status_code == 404
            if account == peer:
                assert client.post("/api/v1/compiler/confirm", json=review).status_code == 200
                assert client.post(submit, json=body).status_code == 404


def test_role_controls(
    postgres_settings: BackendSettings, database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    from uuid import uuid4

    for key, value in settings_environment(postgres_settings).items():
        monkeypatch.setenv(key, value)
    command.upgrade(Config("alembic.ini"), "head")
    tenant = uuid4()
    viewer = make_account(database, tenant, "reader", "viewer")
    admin = make_account(database, tenant, "admin", "admin")
    outsider = make_account(database, uuid4(), "other", "admin")
    app = create_app(postgres_settings)
    audit = "/api/v1/admin/audit"
    usage = "/api/v1/admin/usage"
    with signed_in(app, viewer) as client:
        assert client.get(AUTH + "/me").json()["role"] == "viewer"
        assert client.post("/api/v1/problems", json={}).status_code == 403
        assert client.get(audit).status_code == 403
    with signed_in(app, admin) as client:
        assert client.get(usage).json()["requests"] == 4
        events = client.get(audit)
        assert any(e["outcome"] == "denied" for e in events.json())
        assert viewer["password"] not in events.text
        with database.engine.begin() as conn:
            conn.execute(
                text("update qx_accounts set role='viewer' where tenant_id=:tenant"),
                {"tenant": tenant},
            )
        assert client.get(usage).status_code == 403
    with signed_in(app, outsider) as client:
        assert client.get(usage).json()["requests"] == 1
        assert not any(e["outcome"] == "denied" for e in client.get(audit).json())


def test_shared_limits(
    postgres_settings: BackendSettings, database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    from concurrent.futures import ThreadPoolExecutor
    from uuid import uuid4

    from app.repositories.security import Controls, Limited

    for key, value in settings_environment(postgres_settings).items():
        monkeypatch.setenv(key, value)
    command.upgrade(Config("alembic.ini"), "head")
    tenant = uuid4()
    account = make_account(database, tenant)
    config = postgres_settings.model_copy(
        update={
            "requests_per_minute": 1,
            "login_per_minute": 1,
            "daily_cap_microusd": 10,
            "bedrock_request_microusd": 6,
        }
    )
    with signed_in(create_app(config), account) as client:
        assert client.get(AUTH + "/me").status_code == 200
        assert client.get(AUTH + "/me").status_code == 429
    with TestClient(create_app(config), base_url=HTTPS) as peer:
        assert peer.post(AUTH + "/login", json=account, headers=LOGIN_HEADER).status_code == 429

    def attempt(_: int) -> bool:
        try:
            Controls(database, config).meter_model(tenant, uuid4())
            return True
        except Limited:
            return False

    with ThreadPoolExecutor(2) as pool:
        assert sum(pool.map(attempt, range(2))) == 1
    assert Controls(database, config).usage(tenant).reserved_microusd == 6
