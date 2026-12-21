from unittest.mock import Mock
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.config import BackendSettings
from app.core.queues import MockQueue, SQSQueue, StepFunctionsQueue, make_queue
from app.main import create_app
from app.schemas.jobs import Ticket
from app.worker import once


def test_adapters(backend_settings: BackendSettings, monkeypatch: pytest.MonkeyPatch) -> None:
    ticket = Ticket(job_id=uuid4(), tenant_id=uuid4(), user_id=uuid4())
    config = backend_settings.model_copy(
        update={
            "queue_region": "us-west-2",
            "sqs_url": "https://example.invalid/test",
            "queue_backend": "sqs",
        }
    )
    api = Mock()
    monkeypatch.setattr(SQSQueue, "client", Mock(return_value=api))
    queue = make_queue(config)
    queue.publish(ticket)
    api.send_message.assert_called_once_with(
        QueueUrl=config.sqs_url, MessageBody=ticket.model_dump_json()
    )
    api.receive_message.return_value = {}
    assert queue.receive() is None
    api.receive_message.return_value = {
        "Messages": [{"Body": ticket.model_dump_json(), "ReceiptHandle": "receipt"}]
    }
    delivery = queue.receive()
    assert delivery and Ticket.model_validate_json(delivery.body) == ticket
    queue.ack(delivery)
    api.delete_message.assert_called_once_with(QueueUrl=config.sqs_url, ReceiptHandle="receipt")
    workflow = make_queue(
        config.model_copy(
            update={"queue_backend": "step_functions", "state_machine_arn": "example"}
        )
    )
    assert isinstance(workflow, StepFunctionsQueue)
    workflow.publish(ticket)
    api.start_execution.assert_called_once_with(
        stateMachineArn="example", name=str(ticket.job_id), input=ticket.model_dump_json()
    )


@pytest.mark.parametrize("backend", ["sqs", "step_functions"])
def test_settings(backend_settings: BackendSettings, backend: str) -> None:
    with pytest.raises(ValidationError):
        BackendSettings.model_validate({**backend_settings.model_dump(), "queue_backend": backend})


def test_mock_and_poison(backend_settings: BackendSettings) -> None:
    config = backend_settings.model_copy(update={"queue_backend": "mock", "tenant_id": uuid4()})
    deps = create_app(config).state.dependencies
    queue = deps.queue
    assert isinstance(queue, MockQueue)
    queue.items.append("bad delivery")
    queue.publish(Ticket(job_id=uuid4(), tenant_id=uuid4(), user_id=uuid4()))
    assert once(deps) and once(deps) and not once(deps)


def test_async_contract(backend_settings: BackendSettings) -> None:
    schema = create_app(backend_settings).openapi()["paths"]
    for path in ("jobs", "compute/quantum", "compute/classical"):
        operation = schema["/api/v1/" + path]["post"]
        assert "202" in operation["responses"] and "200" not in operation["responses"]
        assert "Idempotency-Key" in {p["name"] for p in operation["parameters"]}
