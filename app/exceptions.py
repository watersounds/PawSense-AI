"""Unified exception hierarchy and FastAPI error handlers for PawSense AI."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException


class PawSenseError(Exception):
    """Base domain/API exception rendered in the unified error JSON envelope."""

    status_code: int = 500
    code: str = "internal_error"

    def __init__(
        self,
        message: str,
        *,
        code: str | None = None,
        status_code: int | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        if code is not None:
            self.code = code
        if status_code is not None:
            self.status_code = status_code


class UnauthorizedError(PawSenseError):
    status_code = 401
    code = "unauthorized"


class AuthMisconfiguredError(PawSenseError):
    status_code = 503
    code = "auth_misconfigured"


class BadRequestError(PawSenseError):
    status_code = 400
    code = "bad_request"


class InvalidEventIdError(PawSenseError):
    status_code = 400
    code = "invalid_event_id"


class NotFoundError(PawSenseError):
    status_code = 404
    code = "not_found"


class ConflictError(PawSenseError):
    status_code = 409
    code = "conflict"


class PayloadTooLargeError(PawSenseError):
    status_code = 413
    code = "payload_too_large"


class StorageError(PawSenseError):
    status_code = 500
    code = "storage_error"


class FeatureNotImplementedError(PawSenseError):
    status_code = 501
    code = "not_implemented"


def error_response(status_code: int, code: str, message: str) -> JSONResponse:
    """Build a JSONResponse conforming to ``{"error": {"code": ..., "message": ...}}``."""
    return JSONResponse(
        status_code=status_code,
        content={"error": {"code": code, "message": message}},
    )


def _format_validation_errors(errors: list[dict[str, Any]]) -> str:
    parts: list[str] = []
    for err in errors[:5]:
        loc = ".".join(str(item) for item in err.get("loc", ()))
        msg = str(err.get("msg", "invalid value"))
        parts.append(f"{loc}: {msg}" if loc else msg)
    if len(errors) > 5:
        parts.append(f"(+{len(errors) - 5} more)")
    return "; ".join(parts) if parts else "Request validation failed"


def register_exception_handlers(app: FastAPI) -> None:
    """Attach unified error handlers to a FastAPI application instance."""
    logger = logging.getLogger("pawsense.errors")

    @app.exception_handler(PawSenseError)
    async def handle_pawsense_error(_request: Request, exc: PawSenseError) -> JSONResponse:
        return error_response(exc.status_code, exc.code, exc.message)

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return error_response(
            422,
            "validation_error",
            _format_validation_errors(list(exc.errors())),
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(
        _request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        if exc.status_code == 404:
            code = "not_found"
        elif exc.status_code == 405:
            code = "method_not_allowed"
        elif exc.status_code == 401:
            code = "unauthorized"
        elif exc.status_code == 413:
            code = "payload_too_large"
        else:
            code = "http_error"
        message = str(exc.detail) if exc.detail else f"HTTP {exc.status_code}"
        return error_response(exc.status_code, code, message)

    @app.exception_handler(Exception)
    async def handle_unexpected_exception(request: Request, exc: Exception) -> JSONResponse:
        logger.exception(
            "Unhandled exception during %s %s: %s",
            request.method,
            request.url.path,
            exc.__class__.__name__,
        )
        return error_response(500, "internal_error", "Internal server error")
