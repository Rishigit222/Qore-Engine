import json
from importlib.metadata import version
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from app.config import BackendSettings
from app.core.dependencies import get_system_service
from app.main import create_app
from app.services.system import RuntimeState, SystemService


class FakeHealthRepository:
    """Explicit test-only stand-in; real DB integration is a separate suite."""

    def __init__(self, available: bool) -> None:
        self.available = available

    def check(self) -> bool:
        return self.available


def test_health_and_readiness_without_lifespan(backend_settings: BackendSettings) -> None:
    client = TestClient(create_app(backend_settings))
    assert client.get("/health").status_code == 200
    response = client.get("/ready")
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "service_not_ready"
    assert response.headers["X-Request-ID"] == response.json()["request_id"]


def test_routes_with_explicit_service_override(
    backend_settings: BackendSettings, capsys: pytest.CaptureFixture[str]
) -> None:
    app = create_app(backend_settings)
    repository = FakeHealthRepository(True)
    service = SystemService(
        version=version("qx-backend"),
        environment="test",
        runtime=RuntimeState(started=True),
        health_repository=repository,
    )
    app.dependency_overrides[get_system_service] = lambda: service
    with TestClient(app) as client:
        health = client.get("/health")
        assert health.status_code == 200
        assert health.json()["status"] == "alive"
        ready = client.get("/ready")
        assert ready.status_code == 200
        assert ready.json()["database"] == "connected"
        info = client.get("/api/v1/system/info")
        assert info.json() == {
            "service": "qx-backend",
            "version": version("qx-backend"),
            "api_version": "v1",
            "environment": "test",
        }
        assert UUID(info.headers["X-Request-ID"]).version == 4
        assert client.get("/api/v1/health/live").json() == health.json()
        assert client.get("/api/v1/health/ready").json()["status"] == "ready"
        assert set(client.get("/openapi.json").json()["paths"]) == {
            "/api/v1/auth/login",
            "/api/v1/auth/logout",
            "/api/v1/auth/me",
            "/api/v1/admin/audit",
            "/api/v1/admin/usage",
            "/api/v1/compiler/parse",
            "/api/v1/compiler/confirm",
            "/api/v1/compiler/validate",
            "/api/v1/compiler/clarify",
            "/api/v1/problems",
            "/api/v1/solvers",
            "/api/v1/compute/classical",
            "/api/v1/compute/quantum",
            "/api/v1/quantum/devices",
            "/api/v1/router/decide",
            "/api/v1/evaluations",
            "/api/v1/experiments",
            "/api/v1/experiments/{id}",
            "/api/v1/analytics/routing",
            "/api/v1/analytics/benchmarks",
            "/api/v1/jobs",
            "/api/v1/jobs/{id}",
            "/api/v1/jobs/{id}/cancel",
            "/api/v1/executions/{id}",
            "/api/v1/problems/{problem_id}",
            "/api/v1/problems/{problem_id}/features",
            "/health",
            "/ready",
            "/api/v1/system/info",
        }
        repository.available = False
        assert client.get("/ready").status_code == 503
        assert client.get("/health").status_code == 200
        assert client.get("/missing").json()["error"]["code"] == "not_found"
    logs = [json.loads(line) for line in capsys.readouterr().err.splitlines()]
    assert logs[0]["event"] == "application_startup"
    assert logs[-1]["event"] == "application_shutdown"
    assert any(record.get("status_code") == 503 for record in logs)


def test_production_disables_docs(backend_settings: BackendSettings) -> None:
    settings = BackendSettings.model_validate(
        {
            **backend_settings.model_dump(),
            "environment": "production",
            "redis_url": "rediss://localhost",
            "db_sslmode": "verify-full",
        }
    )
    with TestClient(create_app(settings)) as client:
        assert client.get("/docs").status_code == 404
        assert client.get("/openapi.json").status_code == 404
        assert client.get("/health").status_code == 200


def test_versioned_contract(compiler_client: TestClient) -> None:
    from pathlib import Path

    client = compiler_client
    schema = client.get("/openapi.json").json()
    post = schema["paths"]["/api/v1/problems"]["post"]
    for shape in (post["requestBody"], post["responses"]["201"]):
        discriminator = shape["content"]["application/json"]["schema"]["discriminator"]
        assert discriminator["propertyName"] == "schema_version"
        assert set(discriminator["mapping"]) == {"1.0.0", "1.1.0"}
    assert "placement" in schema["components"]["schemas"]["CloudCreate"]["required"]
    body = json.loads(Path("examples/cloud-problem.json").read_text())
    response = client.post("/api/v1/compiler/validate", json=body)
    assert response.status_code == 200 and response.json()["placement"] == body["placement"]


def test_production_requires_session(backend_settings: BackendSettings) -> None:
    settings = BackendSettings.model_validate(
        {
            **backend_settings.model_dump(),
            "environment": "production",
            "redis_url": "rediss://localhost",
            "db_sslmode": "verify-full",
            "tenant_id": None,
        }
    )
    with TestClient(create_app(settings)) as client:
        assert client.get("/api/v1/problems").status_code == 401


def test_security_contract(backend_settings: BackendSettings) -> None:
    with TestClient(create_app(backend_settings)) as client:
        schema = client.get("/openapi.json").json()
        scheme = schema["components"]["securitySchemes"]["QXSession"]
        assert scheme["in"] == "cookie" and scheme["name"] == "__Host-qx_session"
        for path, methods in schema["paths"].items():
            if not path.startswith(
                (
                    "/api/v1/auth",
                    "/api/v1/compiler",
                    "/api/v1/problems",
                    "/api/v1/solvers",
                    "/api/v1/compute",
                    "/api/v1/quantum",
                    "/api/v1/router",
                    "/api/v1/evaluations",
                    "/api/v1/experiments",
                    "/api/v1/analytics",
                    "/api/v1/jobs",
                    "/api/v1/executions",
                )
            ):
                continue
            for method, operation in methods.items():
                if not path.endswith("/login"):
                    assert operation["security"] == [{"QXSession": []}]
                    url = path.replace("{problem_id}", "00000000-0000-0000-0000-000000000000")
                    assert client.request(method, url).status_code == 401
                if method == "post":
                    assert any(
                        p["name"].lower() == "x-qx-csrf" and p["required"]
                        for p in operation["parameters"]
                    )


def test_solver_openapi_and_injection(backend_settings: BackendSettings) -> None:
    from app.core.security import current_user
    from app.solvers.registry import SolverRegistry

    path = "/api/v1/solvers"
    app = create_app(backend_settings, registry=SolverRegistry(planned=["test.future"]))
    with TestClient(app) as client:
        assert client.get(path).status_code == 401
        schema = client.get("/openapi.json").json()
        operation = schema["paths"][path]["get"]
        assert operation["security"] == [{"QXSession": []}]
        response = operation["responses"]["200"]["content"]["application/json"]["schema"]
        assert response["type"] == "array"
        assert response["items"]["discriminator"]["propertyName"] == "available"
        for variant in ("Available", "Unavailable"):
            assert "available" in schema["components"]["schemas"][variant]["required"]
        app.dependency_overrides[current_user] = lambda: None
        assert client.get(path).json() == [
            {"id": "test.future", "available": False, "reason": "not_implemented"}
        ]
        assert client.post(path).status_code == 405
