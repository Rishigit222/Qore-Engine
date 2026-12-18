"""Versioned HTTP contracts with no credentials or database topology."""

from typing import Literal

from qx.api.schemas import APIModel, ReadyHealth
from qx.config import Environment


class DatabaseReady(ReadyHealth):
    database: Literal["connected"] = "connected"


class SystemInfo(APIModel):
    service: Literal["qx-backend"] = "qx-backend"
    version: str
    api_version: Literal["v1"] = "v1"
    environment: Environment
