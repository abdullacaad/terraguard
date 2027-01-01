from __future__ import annotations

import logging
import os
import random
import signal
import threading
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import urlparse

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Gauge,
    generate_latest,
)

LOG = logging.getLogger("terraguard-worker")
logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format='{"level":"%(levelname)s","logger":"%(name)s","message":"%(message)s"}',
)

REGISTRY = CollectorRegistry()
PROCESSED = Counter(
    "terraguard_worker_messages_processed_total",
    "Messages processed by the worker.",
    registry=REGISTRY,
)
QUEUE_DEPTH = Gauge(
    "terraguard_worker_queue_depth_simulated",
    "Depth of the worker in-memory fallback queue (SIMULATED, not SQS depth).",
    registry=REGISTRY,
)
WORKER_UP = Gauge("terraguard_worker_up", "Worker process is running.", registry=REGISTRY)
FALLBACK_ACTIVE = Gauge(
    "terraguard_worker_simulated_queue_active",
    "One when the in-memory simulated queue is active.",
    registry=REGISTRY,
)

_STOP = threading.Event()


class InMemoryQueue:
    """Small deterministic fallback queue for local demos and tests."""

    def __init__(self, messages: list[str] | None = None):
        self._messages = deque(messages or ["demo-event-1", "demo-event-2", "demo-event-3"])
        self._lock = threading.Lock()

    def receive(self, max_messages: int = 1) -> list[str]:
        with self._lock:
            result = []
            for _ in range(min(max_messages, len(self._messages))):
                result.append(self._messages.popleft())
            QUEUE_DEPTH.set(len(self._messages))
            return result

    def acknowledge(self, _: str) -> None:
        return None

    def depth(self) -> int:
        with self._lock:
            return len(self._messages)


class SQSQueue:
    def __init__(self, client: Any, queue_url: str):
        self.client = client
        self.queue_url = queue_url

    def receive(self, max_messages: int = 1) -> list[dict[str, str]]:
        response = self.client.receive_message(
            QueueUrl=self.queue_url,
            MaxNumberOfMessages=max_messages,
            WaitTimeSeconds=1,
        )
        return response.get("Messages", [])

    def acknowledge(self, message: dict[str, str]) -> None:
        self.client.delete_message(
            QueueUrl=self.queue_url,
            ReceiptHandle=message["ReceiptHandle"],
        )


def build_sqs_queue() -> SQSQueue:
    endpoint = os.getenv("AWS_ENDPOINT_URL", "http://localstack:4566")
    queue_name = os.getenv("SQS_QUEUE_NAME", "terraguard-events")
    region = os.getenv("AWS_DEFAULT_REGION", "us-east-1")
    client = boto3.client(
        "sqs",
        endpoint_url=endpoint,
        region_name=region,
        aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID", "test"),
        aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY", "test"),
        config=Config(connect_timeout=2, read_timeout=4, retries={"max_attempts": 1}),
    )
    response = client.get_queue_url(QueueName=queue_name)
    return SQSQueue(client, response["QueueUrl"])


def process_message(message: Any) -> None:
    """Replace this function with application-specific, idempotent work."""
    LOG.info("processed message: %s", str(message)[:200])
    PROCESSED.inc()


def poll_forever(
    queue: Any,
    stop_event: threading.Event = _STOP,
    idle_seconds: float = 1.0,
    max_backoff: float = 30.0,
) -> None:
    backoff = 1.0
    while not stop_event.is_set():
        try:
            messages = queue.receive(max_messages=5)
            if not messages:
                stop_event.wait(idle_seconds)
                continue
            for message in messages:
                if stop_event.is_set():
                    break
                process_message(message)
                queue.acknowledge(message)
            backoff = 1.0
        except (BotoCoreError, ClientError, OSError, RuntimeError) as exc:
            LOG.warning("queue polling failed; retrying with exponential backoff: %s", exc)
            delay = min(backoff, max_backoff) + random.uniform(0, min(0.25, backoff / 4))
            stop_event.wait(delay)
            backoff = min(backoff * 2, max_backoff)


def metrics_server(port: int = 9101) -> ThreadingHTTPServer:
    class MetricsHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            if urlparse(self.path).path != "/metrics":
                self.send_error(404)
                return
            payload = generate_latest(REGISTRY)
            self.send_response(200)
            self.send_header("Content-Type", CONTENT_TYPE_LATEST)
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *_: Any) -> None:
            return

    server = ThreadingHTTPServer(("0.0.0.0", port), MetricsHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def run() -> None:
    WORKER_UP.set(1)
    server = metrics_server(int(os.getenv("METRICS_PORT", "9101")))
    queue: Any
    try:
        queue = build_sqs_queue()
        FALLBACK_ACTIVE.set(0)
        LOG.info("connected to SQS queue")
    except (BotoCoreError, ClientError, OSError, KeyError) as exc:
        LOG.warning(
            "AWS/LocalStack unavailable (%s); switching to SIMULATED in-memory queue",
            exc,
        )
        queue = InMemoryQueue()
        FALLBACK_ACTIVE.set(1)

    def stop(*_: Any) -> None:
        _STOP.set()

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        poll_forever(queue)
    finally:
        WORKER_UP.set(0)
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    run()
