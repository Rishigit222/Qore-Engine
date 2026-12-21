"""Delivery carries IDs only. PostgreSQL owns the claim and terminal state."""

from collections import deque
from dataclasses import dataclass
from functools import cached_property
from importlib import import_module
from typing import Any, Protocol

from app.config import BackendSettings
from app.schemas.jobs import Ticket


@dataclass(frozen=True)
class Delivery:
    body: str
    receipt: str


class Queue(Protocol):
    def publish(self, ticket: Ticket) -> None: ...
    def receive(self) -> Delivery | None: ...
    def ack(self, item: Delivery) -> None: ...


class MockQueue:
    """Explicit in-process test double. No external service or durability."""

    def __init__(self) -> None:
        self.items: deque[str] = deque()

    def publish(self, ticket: Ticket) -> None:
        self.items.append(ticket.model_dump_json())

    def receive(self) -> Delivery | None:
        if not self.items:
            return None
        return Delivery(self.items[0], self.items[0])

    def ack(self, item: Delivery) -> None:
        self.items.remove(item.receipt)


class RedisQueue:
    key = "qx:jobs:v1"
    lease = """
    local now = tonumber(redis.call('TIME')[1])
    local jobs = redis.call('ZRANGEBYSCORE', KEYS[1], '-inf', now, 'LIMIT', 0, 1)
    if #jobs == 0 then return nil end
    redis.call('ZADD', KEYS[1], now + 90, jobs[1])
    return jobs[1]
    """

    def __init__(self, url: str) -> None:
        self.client = import_module("redis").Redis.from_url(
            url,
            decode_responses=True,
            socket_connect_timeout=2,
            socket_timeout=3,
            retry=import_module("redis.retry").Retry(import_module("redis.backoff").NoBackoff(), 0),
        )

    def publish(self, ticket: Ticket) -> None:
        self.client.zadd(self.key, {ticket.model_dump_json(): self.client.time()[0]}, nx=True)

    def receive(self) -> Delivery | None:
        body = self.client.eval(self.lease, 1, self.key)
        return Delivery(body, body) if body else None

    def ack(self, item: Delivery) -> None:
        self.client.zrem(self.key, item.receipt)


class SQSQueue:
    def __init__(self, settings: BackendSettings):
        self.settings = settings

    def client(self, service: str) -> Any:
        config = import_module("botocore.config").Config(
            connect_timeout=2, read_timeout=8, retries={"total_max_attempts": 1}
        )
        return import_module("boto3").client(
            service, region_name=self.settings.queue_region, config=config
        )

    @cached_property
    def sqs(self) -> Any:
        return self.client("sqs")

    def publish(self, ticket: Ticket) -> None:
        self.sqs.send_message(QueueUrl=self.settings.sqs_url, MessageBody=ticket.model_dump_json())

    def receive(self) -> Delivery | None:
        messages = self.sqs.receive_message(
            QueueUrl=self.settings.sqs_url,
            MaxNumberOfMessages=1,
            WaitTimeSeconds=5,
            VisibilityTimeout=90,
        ).get("Messages")
        if not messages:
            return None
        return Delivery(messages[0]["Body"], messages[0]["ReceiptHandle"])

    def ack(self, item: Delivery) -> None:
        self.sqs.delete_message(QueueUrl=self.settings.sqs_url, ReceiptHandle=item.receipt)


class StepFunctionsQueue(SQSQueue):
    """Standard workflow forwards the ticket to the configured SQS queue."""

    def publish(self, ticket: Ticket) -> None:
        self.client("stepfunctions").start_execution(
            stateMachineArn=self.settings.state_machine_arn,
            name=str(ticket.job_id),
            input=ticket.model_dump_json(),
        )


def make_queue(settings: BackendSettings) -> Queue:
    if settings.queue_backend == "mock":
        return MockQueue()
    if settings.queue_backend == "sqs":
        return SQSQueue(settings)
    if settings.queue_backend == "step_functions":
        return StepFunctionsQueue(settings)
    return RedisQueue(settings.redis_url.get_secret_value())
