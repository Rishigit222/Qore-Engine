"""One bounded execution at a time per worker process."""

import logging
from time import sleep

from pydantic import ValidationError

from app.core.dependencies import Dependencies
from app.main import create_app
from app.schemas.jobs import Ticket
from app.services.jobs import process


def once(deps: Dependencies) -> bool:
    delivery = deps.queue.receive()
    if delivery is None:
        return False
    try:
        ticket = Ticket.model_validate_json(delivery.body)
    except ValidationError:
        logging.warning("Rejected malformed job ticket")
    else:
        with deps.telemetry.span("worker.delivery"):
            process(deps, ticket)
    deps.queue.ack(delivery)
    return True


def main() -> None:
    deps: Dependencies = create_app().state.dependencies
    try:
        while True:
            try:
                if not once(deps):
                    sleep(0.25)
            except Exception:
                logging.error("Worker delivery failed, awaiting redelivery")
                sleep(2)
    finally:
        deps.database.dispose()
        deps.telemetry.close()
