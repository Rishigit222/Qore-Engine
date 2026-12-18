"""Pure ASGI request correlation, sanitized failures and access logging."""

import logging
from time import perf_counter
from uuid import uuid4

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from qx.api.access_log import log_request
from qx.api.errors import error_response


class RequestContextMiddleware:
    """Own correlation for the full HTTP request/response lifecycle."""

    def __init__(self, app: ASGIApp, *, logger: logging.Logger) -> None:
        self.app = app
        self.logger = logger

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        # Always generate an ID locally. Never trust arbitrary inbound IDs.
        request_id = uuid4()
        scope.setdefault("state", {})["request_id"] = request_id
        started_at = perf_counter()
        status_code: int | None = None
        completed = False
        failed = False

        async def send_with_context(message: Message) -> None:
            nonlocal status_code, completed
            if message["type"] == "http.response.start":
                status_code = message["status"]
                headers = MutableHeaders(scope=message)
                headers["X-Request-ID"] = str(request_id)
                headers["Cache-Control"] = "no-store"
                headers["X-Content-Type-Options"] = "nosniff"
            await send(message)
            if message["type"] == "http.response.body" and not message.get("more_body", False):
                completed = True

        try:
            await self.app(scope, receive, send_with_context)
        except Exception:
            failed = True
            if status_code is not None:
                # A response has already begun. Never send a second status line
                # or expose the original exception (future streaming endpoints).
                raise RuntimeError("HTTP response interrupted.") from None
            response = error_response(500, request_id)
            await response(scope, receive, send_with_context)
        finally:
            log_request(
                self.logger,
                scope,
                request_id=request_id,
                status_code=status_code,
                duration_ms=round((perf_counter() - started_at) * 1000, 3),
                completed=completed,
                failed=failed,
            )
