"""Allowlisted OpenTelemetry spans emitted as CloudWatch embedded metrics."""

import json
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from time import time

from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor, SpanExporter, SpanExportResult
from opentelemetry.sdk.trace.sampling import ALWAYS_ON
from opentelemetry.trace import Span, StatusCode
from starlette.types import ASGIApp, Message, Receive, Scope, Send


class CloudWatchExporter(SpanExporter):
    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        for s in spans:
            if s.start_time is None or s.end_time is None or s.context is None:
                continue
            attrs = s.attributes or {}
            print(
                json.dumps(
                    {
                        "_aws": {
                            "Timestamp": int(time() * 1000),
                            "CloudWatchMetrics": [
                                {
                                    "Namespace": "QX/Application",
                                    "Dimensions": [["Operation"]],
                                    "Metrics": [
                                        {"Name": "Latency", "Unit": "Milliseconds"},
                                        {"Name": "Errors", "Unit": "Count"},
                                    ],
                                }
                            ],
                        },
                        "Operation": s.name,
                        "Latency": (s.end_time - s.start_time) / 1e6,
                        "Errors": int(s.status.status_code == StatusCode.ERROR),
                        "trace_id": format(s.context.trace_id, "032x"),
                        "status": attrs.get("http.response.status_code"),
                        "request_id": attrs.get("qx.request_id"),
                    }
                ),
                flush=True,
            )
        return SpanExportResult.SUCCESS


class Telemetry:
    def __init__(self, enabled: bool):
        self.provider = (
            TracerProvider(shutdown_on_exit=False, sampler=ALWAYS_ON) if enabled else None
        )
        if self.provider:
            self.provider.add_span_processor(SimpleSpanProcessor(CloudWatchExporter()))

    @contextmanager
    def span(self, name: str) -> Iterator[Span | None]:
        if self.provider:
            with self.provider.get_tracer("qx").start_as_current_span(
                name, record_exception=False
            ) as span:
                yield span
        else:
            yield None

    def close(self) -> None:
        if self.provider:
            self.provider.shutdown()


class TraceHTTP:
    def __init__(self, app: ASGIApp, telemetry: Telemetry):
        self.app = app
        self.telemetry = telemetry

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        with self.telemetry.span("http") as span:

            async def respond(message: Message) -> None:
                if message["type"] == "http.response.start":
                    if span:
                        span.set_attribute("http.response.status_code", message["status"])
                        span.set_attribute(
                            "qx.request_id", str(scope["state"].get("request_id", ""))
                        )
                        if message["status"] >= 500:
                            span.set_status(StatusCode.ERROR)
                    if scope["scheme"] == "https":
                        message.setdefault("headers", []).append(
                            (b"strict-transport-security", b"max-age=31536000")
                        )
                await send(message)

            await self.app(scope, receive, respond)
