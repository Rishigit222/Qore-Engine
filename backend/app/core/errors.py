"""Application-layer errors and their HTTP translation."""

from fastapi import Request
from starlette.responses import JSONResponse

from qx.api.errors import error_response, request_id_from


async def service_not_ready_handler(request: Request, _exc: Exception) -> JSONResponse:
    return error_response(503, request_id_from(request))


async def limited_handler(request: Request, _exc: Exception) -> JSONResponse:
    return error_response(429, request_id_from(request))
