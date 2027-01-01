"""Consistent REST JSON envelope helpers: { 'data': ..., 'error': ... }."""
from typing import Any
from fastapi.responses import JSONResponse


def ok_envelope(data: Any) -> dict[str, Any]:
    return {"data": data, "error": None}


def error_envelope(error: Any) -> dict[str, Any]:
    return {"data": None, "error": error}


def json_ok(data: Any, status_code: int = 200) -> JSONResponse:
    return JSONResponse(content=ok_envelope(data), status_code=status_code)


def json_error(error: Any, status_code: int = 400) -> JSONResponse:
    return JSONResponse(content=error_envelope(error), status_code=status_code)
