"""Gateway-owned JSON access logging, with no raw request inputs."""

import json
import logging
from typing import Final
from uuid import UUID

from starlette.types import Scope

from qx.config import LogLevel

_HTTP_METHODS: Final = frozenset(
    {"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "CONNECT", "TRACE"}
)


def create_access_logger(level: LogLevel) -> logging.Logger:
    """Create a logger per app; do not alter global logging configuration."""
    logger = logging.Logger("qx.api.access", level=level)
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(handler)
    logger.propagate = False
    return logger


def log_request(
    logger: logging.Logger,
    scope: Scope,
    *,
    request_id: UUID,
    status_code: int | None,
    duration_ms: float,
    completed: bool,
    failed: bool,
) -> None:
    """Log response status and measured elapsed time; never log raw paths or data."""
    method = scope["method"]
    route = getattr(scope.get("route"), "path", None)
    if failed or (status_code is not None and status_code >= 500):
        level = logging.ERROR
    elif not completed or (status_code is not None and status_code >= 400):
        level = logging.WARNING
    else:
        level = logging.INFO

    logger.log(
        level,
        json.dumps(
            {
                "event": "http_request",
                "level": logging.getLevelName(level),
                "request_id": str(request_id),
                "method": method if method in _HTTP_METHODS else "OTHER",
                "route": route if isinstance(route, str) else None,
                "status_code": status_code,
                "duration_ms": duration_ms,
                "completed": completed,
                "unhandled_error": failed,
            },
            sort_keys=True,
        ),
    )
