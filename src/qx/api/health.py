"""Versioned, process-local liveness and readiness checks."""

from dataclasses import dataclass

from fastapi import APIRouter, HTTPException

from qx.api.schemas import ErrorEnvelope, LiveHealth, ReadyHealth


@dataclass(slots=True)
class GatewayRuntime:
    """State owned by one app instance; no external services exist in Phase 1."""

    version: str
    ready: bool = False


def create_health_router(runtime: GatewayRuntime, *, api_prefix: str) -> APIRouter:
    # Set the complete prefix on the leaf router so the logged route template
    # remains fully qualified even with lazy router inclusion.
    router = APIRouter(prefix=f"{api_prefix}/health", tags=["health"])

    @router.get("/live", response_model=LiveHealth)
    async def liveness() -> LiveHealth:
        """Return 200 if the HTTP process is serving the request."""
        return LiveHealth(version=runtime.version)

    @router.get(
        "/ready",
        response_model=ReadyHealth,
        responses={503: {"model": ErrorEnvelope, "description": "Gateway not ready"}},
    )
    async def readiness() -> ReadyHealth:
        """Return 200 only after ASGI lifespan startup has completed."""
        if not runtime.ready:
            raise HTTPException(status_code=503)
        return ReadyHealth(version=runtime.version)

    return router
