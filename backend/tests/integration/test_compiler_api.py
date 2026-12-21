from unittest.mock import Mock

from fastapi.testclient import TestClient

from app.compiler.providers import BedrockProvider
from app.config import BackendSettings
from app.main import create_app

BASE = "/api/v1/compiler/"
POLICY = {"time_limit_seconds": 30, "budget": 1.5, "currency": "USD"}


def test_roundtrip(backend_settings: BackendSettings) -> None:
    with TestClient(create_app(backend_settings)) as client:
        body = {"text": "Minimize 4 workers"}
        missing = client.post(BASE + "parse", json=body).json()
        assert missing["questions"] and missing["problem"] is None
        answers = ["workers is an integer from 0 to 10", "workers must be at least 3"]
        result = client.post(
            BASE + "clarify", json={**body, "answers": answers, "policy": POLICY}
        ).json()
        assert result["provider"] == "mock" and result["status"] == "compiled"
        problem = result["problem"]
        assert problem["objective"]["coefficients"] == {"workers": 4}
        assert problem["constraints"][0]["rhs"] == 3
        assert client.post(BASE + "validate", json=problem).json() == problem
        problem["constraints"][0]["operator"] = "!="
        assert client.post(BASE + "validate", json=problem).status_code == 422
        assert client.post(BASE + "parse", json={"text": "x;" * 33}).status_code == 422


def test_upstream_errors(backend_settings: BackendSettings) -> None:
    app = create_app(backend_settings)
    sdk = Mock()
    app.state.compiler_provider = BedrockProvider("test", "test", sdk)
    with TestClient(app) as client:
        sdk.converse.return_value = {}
        assert client.post(BASE + "parse", json={"text": "help"}).status_code == 502
        assert sdk.converse.call_count == 2
        sdk.converse.side_effect = RuntimeError("sensitive details")
        response = client.post(BASE + "parse", json={"text": "help"})
        assert response.status_code == 503 and "sensitive" not in response.text
