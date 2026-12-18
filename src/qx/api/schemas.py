"""Strict, versioned HTTP response contracts (not computational problem IR)."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

ErrorCode = Literal[
    "bad_request",
    "unauthorized",
    "forbidden",
    "not_found",
    "method_not_allowed",
    "conflict",
    "payload_too_large",
    "unsupported_media_type",
    "invalid_request",
    "too_many_requests",
    "service_not_ready",
    "internal_server_error",
    "http_error",
]


class APIModel(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)


class LiveHealth(APIModel):
    status: Literal["alive"] = "alive"
    service: Literal["qx-backend"] = "qx-backend"
    version: str


class ReadyHealth(APIModel):
    status: Literal["ready"] = "ready"
    service: Literal["qx-backend"] = "qx-backend"
    version: str


class ErrorDetail(APIModel):
    code: ErrorCode
    message: str


class ErrorEnvelope(APIModel):
    error: ErrorDetail
    request_id: UUID
