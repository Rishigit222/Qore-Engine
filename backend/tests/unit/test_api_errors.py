import json
from uuid import uuid4

import pytest
from pydantic import ValidationError

from qx.api.errors import error_response
from qx.api.schemas import ErrorDetail, ErrorEnvelope, LiveHealth


def test_error_contract_and_safe_headers() -> None:
    request_id = uuid4()
    response = error_response(
        401,
        request_id,
        headers={"WWW-Authenticate": "Bearer", "X-Private": "not-for-response"},
    )
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"
    assert "X-Private" not in response.headers
    envelope = ErrorEnvelope.model_validate_json(bytes(response.body))
    assert envelope.request_id == request_id
    assert envelope.error.code == "unauthorized"


def test_unknown_status_has_generic_error() -> None:
    response = error_response(418, uuid4())
    assert response.status_code == 418
    assert json.loads(bytes(response.body))["error"]["code"] == "http_error"


def test_response_models_are_strict_and_frozen() -> None:
    with pytest.raises(ValidationError):
        LiveHealth(version=1)  # type: ignore[arg-type]
    with pytest.raises(ValidationError, match="extra"):
        LiveHealth(version="0.2.0", unexpected="field")  # type: ignore[call-arg]
    error = ErrorDetail(code="not_found", message="Not found")
    with pytest.raises(ValidationError, match="frozen"):
        error.message = "changed"  # type: ignore[misc]
