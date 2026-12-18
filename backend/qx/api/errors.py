"""Sanitized HTTP errors shared by exception handlers and middleware."""

from collections.abc import Mapping
from typing import Final, cast
from uuid import UUID

from fastapi import Request
from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse

from qx.api.schemas import ErrorCode, ErrorDetail, ErrorEnvelope

_MESSAGES: Final[dict[int, tuple[ErrorCode, str]]] = {
    400: ("bad_request", "The request is invalid."),
    401: ("unauthorized", "Authentication is required."),
    403: ("forbidden", "The request is forbidden."),
    404: ("not_found", "The requested resource was not found."),
    405: ("method_not_allowed", "This HTTP method is not allowed."),
    409: ("conflict", "The request conflicts with the current state."),
    413: ("payload_too_large", "The request payload is too large."),
    415: ("unsupported_media_type", "The media type is not supported."),
    422: ("invalid_request", "Request validation failed."),
    429: ("too_many_requests", "Too many requests."),
    500: ("internal_server_error", "An internal server error occurred."),
    503: ("service_not_ready", "The service is not ready."),
}


def request_id_from(request: Request) -> UUID:
    """Read the server-generated correlation ID set by HTTP middleware."""
    return cast(UUID, request.state.request_id)


def error_response(
    status_code: int,
    request_id: UUID,
    *,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    """Return a safe error body, never including exception text or request input."""
    code, message = _MESSAGES.get(
        status_code, ("http_error", "The request could not be completed.")
    )
    envelope = ErrorEnvelope(
        error=ErrorDetail(code=code, message=message),
        request_id=request_id,
    )
    # Preserve protocol-significant headers (e.g. Allow and WWW-Authenticate).
    # The caller is application code; do not allow arbitrary headers to echo inputs.
    allowed = {"allow", "www-authenticate", "retry-after"}
    safe_headers = {key: value for key, value in (headers or {}).items() if key.lower() in allowed}
    return JSONResponse(
        status_code=status_code,
        content=envelope.model_dump(mode="json"),
        headers=safe_headers,
    )


async def http_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Handle FastAPI and Starlette HTTP errors, including routing errors."""
    http_exc = cast(HTTPException, exc)
    return error_response(http_exc.status_code, request_id_from(request), headers=http_exc.headers)


async def validation_exception_handler(request: Request, _exc: Exception) -> JSONResponse:
    """Do not echo submitted values, field paths, or validator internals."""
    return error_response(422, request_id_from(request))
