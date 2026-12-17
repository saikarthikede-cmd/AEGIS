"""Typed application errors and API exception handlers.

Internal exception details are never returned to clients. Each error carries a
stable machine-readable code so the frontend can react without parsing prose.
"""

from __future__ import annotations

import logging
from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger(__name__)


class AegisError(Exception):
    """Base class for expected, client-safe failures."""

    code = "aegis_error"
    status_code = HTTPStatus.INTERNAL_SERVER_ERROR

    def __init__(self, message: str, *, details: dict | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}


class NotFoundError(AegisError):
    code = "not_found"
    status_code = HTTPStatus.NOT_FOUND


class ConflictError(AegisError):
    code = "conflict"
    status_code = HTTPStatus.CONFLICT


class ValidationError(AegisError):
    code = "validation_error"
    status_code = HTTPStatus.UNPROCESSABLE_ENTITY


class AuthenticationError(AegisError):
    code = "unauthenticated"
    status_code = HTTPStatus.UNAUTHORIZED


class PolicyDeniedError(AegisError):
    """A deterministic security policy refused the operation."""

    code = "policy_denied"
    status_code = HTTPStatus.FORBIDDEN


class SecurityUnavailableError(AegisError):
    """A mandatory security control is unavailable; fail closed."""

    code = "security_control_unavailable"
    status_code = HTTPStatus.SERVICE_UNAVAILABLE


class PayloadTooLargeError(AegisError):
    code = "payload_too_large"
    status_code = HTTPStatus.REQUEST_ENTITY_TOO_LARGE


class NoMatchingContentError(AegisError):
    """Retrieval returned nothing usable; there is no payload to approve."""

    code = "no_matching_content"
    status_code = HTTPStatus.UNPROCESSABLE_ENTITY


class StorageBusyError(AegisError):
    """Transient write contention (SQLite single-writer). Safe to retry."""

    code = "storage_busy"
    status_code = HTTPStatus.SERVICE_UNAVAILABLE


def _error_body(code: str, message: str, details: dict | None = None) -> dict:
    body: dict = {"error": {"code": code, "message": message}}
    if details:
        body["error"]["details"] = details
    return body


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AegisError)
    async def _handle_aegis_error(_: Request, exc: AegisError) -> JSONResponse:
        if exc.status_code >= 500:
            logger.error("aegis_error code=%s", exc.code, exc_info=exc)
        return JSONResponse(
            status_code=int(exc.status_code),
            content=_error_body(exc.code, exc.message, exc.details),
        )

    @app.exception_handler(RequestValidationError)
    async def _handle_validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        # Expose field locations and messages, never raw input values.
        errors = [
            {"loc": list(err.get("loc", [])), "msg": err.get("msg", "invalid value")}
            for err in exc.errors()
        ]
        return JSONResponse(
            status_code=int(HTTPStatus.UNPROCESSABLE_ENTITY),
            content=_error_body(
                "validation_error", "Request validation failed", {"errors": errors}
            ),
        )

    @app.exception_handler(StarletteHTTPException)
    async def _handle_http(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = {
            401: "unauthenticated",
            403: "forbidden",
            404: "not_found",
            405: "method_not_allowed",
            413: "payload_too_large",
        }.get(exc.status_code, "http_error")
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_body(code, str(exc.detail)),
        )

    @app.exception_handler(OperationalError)
    async def _handle_operational(_: Request, exc: OperationalError) -> JSONResponse:
        # A single-writer SQLite backend can time out waiting on the write lock
        # under a burst. That is transient and safe to retry, so return a 503
        # with a stable code instead of a generic 500.
        message = str(exc).lower()
        if "database is locked" in message or "database table is locked" in message:
            logger.warning("storage_busy: sqlite write lock timed out")
            return JSONResponse(
                status_code=int(HTTPStatus.SERVICE_UNAVAILABLE),
                content=_error_body("storage_busy", "Local storage is busy; retry the request"),
            )
        logger.error("operational_error", exc_info=exc)
        return JSONResponse(
            status_code=int(HTTPStatus.INTERNAL_SERVER_ERROR),
            content=_error_body("internal_error", "An internal error occurred"),
        )

    @app.exception_handler(Exception)
    async def _handle_unexpected(request: Request, exc: Exception) -> JSONResponse:
        logger.exception(
            "unhandled_exception path=%s method=%s", request.url.path, request.method
        )
        return JSONResponse(
            status_code=int(HTTPStatus.INTERNAL_SERVER_ERROR),
            content=_error_body("internal_error", "An internal error occurred"),
        )
