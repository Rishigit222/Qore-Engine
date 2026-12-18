"""Reuse the tested Phase 1 HTTP exception and correlation boundary."""

import json
import logging

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException

from app.core.errors import service_not_ready_handler
from app.core.exceptions import ServiceNotReady
from qx.api.access_log import create_access_logger
from qx.api.errors import http_exception_handler, validation_exception_handler
from qx.api.middleware import RequestContextMiddleware
from qx.config import LogLevel


def configure_http_boundary(app: FastAPI, level: LogLevel) -> logging.Logger:
    logger = create_access_logger(level)
    app.add_exception_handler(HTTPException, http_exception_handler)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_exception_handler(ServiceNotReady, service_not_ready_handler)
    app.add_middleware(RequestContextMiddleware, logger=logger)
    return logger


def log_lifecycle(logger: logging.Logger, *, event: str, version: str) -> None:
    logger.info(json.dumps({"event": event, "level": "INFO", "version": version}, sort_keys=True))
