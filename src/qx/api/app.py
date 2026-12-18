"""FastAPI application factory and composition root."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from importlib.metadata import version

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException

from qx.api.access_log import create_access_logger
from qx.api.errors import http_exception_handler, validation_exception_handler
from qx.api.health import GatewayRuntime, create_health_router
from qx.api.middleware import RequestContextMiddleware
from qx.api.schemas import ErrorEnvelope
from qx.config import Settings, load_settings


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build an isolated gateway with validated settings and no network I/O."""
    configuration = settings if settings is not None else load_settings()
    runtime = GatewayRuntime(version=version("qx-backend"))
    local_docs = configuration.environment in {"local", "test"}

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        # Settings and routes are constructed before startup. There are currently
        # no databases, queues, or solver pools to initialize or probe.
        runtime.ready = True
        try:
            yield
        finally:
            runtime.ready = False

    app = FastAPI(
        title="Project QX API",
        description="Phase 1 gateway: process liveness and readiness only.",
        version=runtime.version,
        debug=False,
        lifespan=lifespan,
        docs_url="/docs" if local_docs else None,
        redoc_url="/redoc" if local_docs else None,
        openapi_url="/openapi.json" if local_docs else None,
        redirect_slashes=False,
        responses={500: {"model": ErrorEnvelope, "description": "Internal server error"}},
    )
    app.add_exception_handler(HTTPException, http_exception_handler)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_middleware(
        RequestContextMiddleware,
        logger=create_access_logger(configuration.log_level),
    )

    app.include_router(create_health_router(runtime, api_prefix="/api/v1"))
    return app
