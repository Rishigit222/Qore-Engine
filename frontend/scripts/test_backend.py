"""Serve a disposable FastAPI and PostgreSQL backend with a mock AI provider."""

import os
import sys
from pathlib import Path
from threading import Event, Thread
from dataclasses import replace
from time import monotonic
from threading import Lock
from uuid import UUID
from pydantic import TypeAdapter

root = Path(__file__).resolve().parents[2] / "backend"
os.chdir(root)
sys.path.insert(0, str(root))

from alembic import command
from alembic.config import Config
import uvicorn
from app.config import BackendSettings
from app.core.queues import MockQueue, Delivery
from app.schemas.jobs import Ticket
from app.database.connection import Database
from app.main import create_app
from app.repositories.auth import Accounts
from app.schemas.auth import Login
from app.services.auth import provision
from app.worker import once
from app.compiler.confirmation import Review, confirm
from app.repositories.executions import Executions
from app.repositories.problems import Problems
from app.routing.benchmarks import benchmark
from app.schemas.documents import CreateDocument
from app.services.problems import ProblemService


def run() -> None:
    if not os.environ.get("QX_TEST_DB_PASSWORD"):
        raise SystemExit("Provide QX_TEST_DB_PASSWORD for the local test database.")
    for key in list(os.environ):
        if key.startswith("QX_") and not key.startswith("QX_TEST_"):
            del os.environ[key]
    os.environ.update(
        QX_ENVIRONMENT="test",
        QX_DB_HOST="127.0.0.1",
        QX_DB_PORT=os.environ.get("QX_TEST_DB_PORT", "55432"),
        QX_DB_NAME="qx_test",
        QX_DB_USER=os.environ.get("QX_TEST_DB_USER", "tester"),
        QX_DB_PASSWORD=os.environ["QX_TEST_DB_PASSWORD"],
        QX_QUEUE_BACKEND="mock",
        QX_AI_PROVIDER="mock",
        # The shared test tenant deliberately signs in repeatedly in one minute.
        # Keep real enforcement; leave application and deployment defaults intact.
        QX_LOGIN_PER_MINUTE="100",
    )
    config = BackendSettings()
    command.upgrade(Config("alembic.ini"), "head")
    db = Database(config)
    try:
        for tenant, username, role in [
            (os.environ["QX_TEST_TENANT"], "qx.tester", "operator"),
            (os.environ["QX_TEST_TENANT"], "qx.viewer", "viewer"),
            (os.environ["QX_TEST_OTHER_TENANT"], "qx.other", "operator"),
        ]:
            provision(
                Accounts(db),
                Login.model_validate(
                    {
                        "tenant_id": tenant,
                        "username": username,
                        "password": os.environ["QX_TEST_PASSWORD"],
                    }
                ),
                role,
            )
    finally:
        db.dispose()
    app = create_app(config)
    # An isolated test account gets real, reproducible offline benchmark runs.
    # No fabricated observations, no production data, and no paid adapter.
    bench_tenant = os.environ.get("QX_TEST_BENCH_TENANT")
    if bench_tenant:
        tenant = UUID(bench_tenant)
        db = app.state.dependencies.database
        user = provision(
            Accounts(db),
            Login.model_validate(
                {
                    "tenant_id": tenant,
                    "username": "qx.bench",
                    "password": os.environ["QX_TEST_PASSWORD"],
                }
            ),
            "operator",
        )
        draft = TypeAdapter(CreateDocument).validate_json(
            (root / "examples" / "classical-feasible.json").read_text()
        )
        with db.session() as session:
            service = ProblemService(Problems(session, tenant))
            document = service.create(draft)
            confirm(
                service,
                user,
                Review(
                    problem_id=document.problem_id,
                    reviewed_problem=draft,
                    confirmed=True,
                ),
            )
        rows = benchmark(
            Executions(db, tenant, user),
            app.state.dependencies.solvers,
            document.problem_id,
        )
        if not rows:
            raise RuntimeError("Real benchmark fixture returned no observations")

    class DelayedMockQueue(MockQueue):
        """A test-only transport. Hold each delivery briefly for UI cancellation."""

        def __init__(self) -> None:
            super().__init__()
            self.lock = Lock()
            self.available: dict[str, float] = {}

        def publish(self, ticket: Ticket) -> None:
            with self.lock:
                key = ticket.model_dump_json()
                if key not in self.available:
                    super().publish(ticket)
                    self.available[key] = monotonic() + 8

        def receive(self) -> Delivery | None:
            with self.lock:
                item = super().receive()
                return (
                    item if item and monotonic() >= self.available[item.body] else None
                )

        def ack(self, item: Delivery) -> None:
            with self.lock:
                super().ack(item)
                self.available.pop(item.body, None)

    app.state.dependencies = replace(app.state.dependencies, queue=DelayedMockQueue())
    stop = Event()

    # Test-only in-process worker with the explicitly mock transport. Actual
    # production process(), solvers, result persistence and evaluator are used.
    # The dispatch delay makes the queued state and cancellation observable.
    def work() -> None:
        while not stop.wait(0.25):
            once(app.state.dependencies)

    worker = Thread(target=work, daemon=True)
    worker.start()
    try:
        uvicorn.run(app, host="127.0.0.1", port=8112, access_log=False)
    finally:
        stop.set()
        worker.join(timeout=65)


if __name__ == "__main__":
    run()
