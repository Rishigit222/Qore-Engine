"""Composition root for the canonical QX FastAPI backend."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from importlib.metadata import version

from fastapi import FastAPI
from sqlalchemy.exc import OperationalError, TimeoutError
from starlette.concurrency import run_in_threadpool

from app.api import (
    admin,
    auth,
    classical,
    compiler,
    evaluations,
    experiments,
    jobs,
    problems,
    quantum,
    routing,
    solvers,
)
from app.api.routes import router
from app.compiler.providers import BedrockProvider, MockProvider
from app.config import BackendSettings, load_settings
from app.core.dependencies import Dependencies
from app.core.errors import limited_handler, service_not_ready_handler
from app.core.http import configure_http_boundary, log_lifecycle
from app.core.queues import make_queue
from app.core.telemetry import Telemetry, TraceHTTP
from app.database.connection import Database
from app.repositories.auth import Accounts
from app.repositories.health import PostgresHealthRepository
from app.repositories.security import Controls, Limited
from app.services.auth import Auth
from app.services.problems import MissingProblem
from app.services.system import RuntimeState, SystemService
from app.solvers.classical import CpSat, Enumeration
from app.solvers.quantum import TARGETS, QuantumSolver
from app.solvers.registry import SolverRegistry
from qx.api.schemas import ErrorEnvelope


def create_app(
    settings: BackendSettings | None = None, *, registry: SolverRegistry | None = None
) -> FastAPI:
    """Create isolated app state and a lazy pool; startup does not require DB availability."""
    config = settings if settings is not None else load_settings()
    installed_version = version("qx-backend")
    database = Database(config)
    telemetry = Telemetry(config.telemetry_enabled)
    controls = Controls(database, config)
    runtime = RuntimeState()
    system = SystemService(
        version=installed_version,
        environment=config.environment,
        runtime=runtime,
        health_repository=PostgresHealthRepository(database.engine),
    )
    local_docs = config.environment in {"local", "test"}

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        runtime.started = True
        log_lifecycle(logger, event="application_startup", version=installed_version)
        try:
            yield
        finally:
            telemetry.close()
            runtime.started = False
            await run_in_threadpool(database.dispose)
            log_lifecycle(logger, event="application_shutdown", version=installed_version)

    app = FastAPI(
        title="Project QX API",
        description="QX-IR storage, compiler, solver discovery and system health.",
        version=installed_version,
        lifespan=lifespan,
        debug=False,
        docs_url="/docs" if local_docs else None,
        redoc_url="/redoc" if local_docs else None,
        openapi_url="/openapi.json" if local_docs else None,
        redirect_slashes=False,
        responses={500: {"model": ErrorEnvelope, "description": "Internal server error"}},
    )
    app.state.dependencies = Dependencies(
        queue=make_queue(config),
        tenant_pin=config.tenant_id,
        solvers=registry
        if registry is not None
        else SolverRegistry(
            [CpSat(), Enumeration(), *(QuantumSolver(key, config) for key in TARGETS)]
        ),
        database=database,
        system=system,
        auth=Auth(Accounts(database), config.tenant_id, controls),
        controls=controls,
        telemetry=telemetry,
    )
    logger = configure_http_boundary(app, config.log_level)
    app.add_middleware(TraceHTTP, telemetry=telemetry)
    app.add_exception_handler(Limited, limited_handler)
    app.include_router(admin.router)
    app.include_router(router)
    app.include_router(auth.router)
    app.include_router(solvers.router)
    app.include_router(classical.router)
    app.include_router(jobs.router)
    app.include_router(evaluations.router)
    app.include_router(experiments.router)
    app.include_router(quantum.router)
    app.include_router(routing.router)
    app.add_exception_handler(MissingProblem, problems.missing)
    app.add_exception_handler(OperationalError, service_not_ready_handler)
    app.add_exception_handler(TimeoutError, service_not_ready_handler)
    app.include_router(problems.router)
    app.state.compiler_provider = (
        BedrockProvider(str(config.bedrock_model_id), str(config.bedrock_region))
        if config.ai_provider == "bedrock"
        else MockProvider()
    )
    app.include_router(compiler.router)
    return app
