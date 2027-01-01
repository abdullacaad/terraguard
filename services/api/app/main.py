from __future__ import annotations

import json
import logging
import os
import time
import uuid
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request, Response
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
)

SERVICE_NAME = "terraguard-api"
VERSION = os.getenv("APP_VERSION", "0.3.0")
ENVIRONMENT = os.getenv("ENVIRONMENT", "dev")
STARTED_AT = time.time()

REQUESTS = Counter(
    "terraguard_http_requests_total",
    "Total HTTP requests handled by the API.",
    ("method", "path", "status"),
)
REQUEST_DURATION = Histogram(
    "terraguard_http_request_duration_seconds",
    "HTTP request duration in seconds.",
    ("method", "path"),
)
UPTIME = Gauge("terraguard_api_uptime_seconds", "API process uptime in seconds.")


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": self.formatTime(record, self.datefmt),
            "level": record.levelname.lower(),
            "logger": record.name,
            "message": record.getMessage(),
        }
        for key in ("request_id", "method", "path", "status_code"):
            value = getattr(record, key, None)
            if value is not None:
                payload[key] = value
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, separators=(",", ":"), default=str)


def configure_logging() -> logging.Logger:
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    root_logger = logging.getLogger()
    root_logger.handlers.clear()
    root_logger.addHandler(handler)
    root_logger.setLevel(os.getenv("LOG_LEVEL", "INFO").upper())
    return logging.getLogger(SERVICE_NAME)


logger = configure_logging()


@asynccontextmanager
async def lifespan(_: FastAPI):
    logger.info("api_started", extra={"environment": ENVIRONMENT, "version": VERSION})
    yield
    logger.info("api_stopped")


app = FastAPI(title="TerraGuard API", version=VERSION, lifespan=lifespan)


@app.middleware("http")
async def request_observability(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
    request.state.request_id = request_id
    started = time.perf_counter()
    status_code = 500
    try:
        response = await call_next(request)
        status_code = response.status_code
        response.headers["X-Request-ID"] = request_id
        return response
    finally:
        duration = time.perf_counter() - started
        path = request.url.path
        REQUESTS.labels(request.method, path, str(status_code)).inc()
        REQUEST_DURATION.labels(request.method, path).observe(duration)
        logger.info(
            "request_completed",
            extra={
                "request_id": request_id,
                "method": request.method,
                "path": path,
                "status_code": status_code,
            },
        )


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": SERVICE_NAME}


@app.get("/ready")
def ready() -> dict[str, str]:
    return {"status": "ready"}


@app.get("/env")
def environment() -> dict[str, Any]:
    return {
        "environment": ENVIRONMENT,
        "version": VERSION,
        "uptime_seconds": round(time.time() - STARTED_AT, 3),
    }


@app.get("/metrics")
def metrics() -> Response:
    UPTIME.set(time.time() - STARTED_AT)
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
