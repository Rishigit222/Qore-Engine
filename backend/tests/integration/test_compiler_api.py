from unittest.mock import Mock

from fastapi.testclient import TestClient

from app.compiler.providers import BedrockProvider

BASE = "/api/v1/compiler/"
POLICY = {"time_limit_seconds": 30, "budget": 1.5, "currency": "USD"}


def test_roundtrip(compiler_client: TestClient) -> None:
    client = compiler_client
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


def test_upstream_errors(compiler_client: TestClient) -> None:
    from typing import cast

    from fastapi import FastAPI

    app = cast(FastAPI, compiler_client.app)
    sdk = Mock()
    app.state.compiler_provider = BedrockProvider("test", "test", sdk)
    client = compiler_client
    sdk.converse.return_value = {}
    assert client.post(BASE + "parse", json={"text": "help"}).status_code == 502
    assert sdk.converse.call_count == 2
    sdk.converse.side_effect = RuntimeError("sensitive details")
    response = client.post(BASE + "parse", json={"text": "help"})
    assert response.status_code == 503 and "sensitive" not in response.text


def test_cloud_clarification(compiler_client: TestClient) -> None:
    import json
    from pathlib import Path

    placement = json.loads(Path("examples/placement.json").read_text())
    text = "Minimize workers; workers integer from 0 to 8"
    partial = {
        "text": text,
        "policy": {"budget": 0},
        "placement": {"workloads": placement["workloads"]},
    }
    first = compiler_client.post(BASE + "parse", json=partial).json()
    assert first["problem"] is None and not first["assumptions"]
    assert first["missing_fields"] == [
        "policy.time_limit_seconds",
        "policy.currency",
        "placement.resources",
        "placement.affinities",
    ]
    assert len(first["questions"]) == len(first["missing_fields"])
    final = compiler_client.post(
        BASE + "clarify", json={"text": text, "policy": POLICY, "placement": placement}
    ).json()
    assert final["problem"]["placement"] == placement
    assert final["confirmation_required"] and not final["missing_fields"]
    assert len(final["assumptions"]) == 4
    assert compiler_client.post(BASE + "validate", json=final["problem"]).json() == final["problem"]


def test_compiler_openapi(compiler_client: TestClient) -> None:
    schema = compiler_client.get("/openapi.json").json()
    paths = schema["paths"]
    for route in ("parse", "clarify"):
        assert {"401", "403", "422", "502", "503"} <= paths[BASE + route]["post"][
            "responses"
        ].keys()
    assert {"404", "409"} <= paths[BASE + "confirm"]["post"]["responses"].keys()
    result = schema["components"]["schemas"]["Result"]["properties"]
    assert {"missing_fields", "assumptions", "confirmation_required"} <= result.keys()


def test_incomplete_inventory(compiler_client: TestClient) -> None:
    import json
    from pathlib import Path

    placement = json.loads(Path("examples/placement.json").read_text())
    del placement["workloads"][0]["memory_mib"]
    del placement["resources"][1]["region"]
    body = {
        "text": "Minimize workers; workers integer from 1 to 4",
        "policy": POLICY,
        "placement": placement,
    }
    response = compiler_client.post(BASE + "parse", json=body)
    assert response.status_code == 200
    assert response.json()["missing_fields"] == [
        "placement.workloads.0.memory_mib",
        "placement.resources.1.region",
    ]
    assert response.json()["problem"] is None
    placement["workloads"][0]["memory_mib"] = -3
    assert compiler_client.post(BASE + "parse", json=body).status_code == 422
