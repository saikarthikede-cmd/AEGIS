"""FastAPI application factory.

Security-relevant middleware is installed here, not in the frontend:
host validation (DNS-rebinding mitigation), request-size limits, strict CORS,
security headers, and request IDs for correlation.
"""

from __future__ import annotations

import logging
import os
import time
import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import Response

from app.api.routes import (
    agents,
    approvals,
    audit,
    company_terms,
    diagnostics,
    documents,
    egress,
    health,
    intelligence,
    policy,
    privacy,
    providers,
    results,
    task_history,
    workspaces,
)
from app.config import Settings, get_settings
from app.core.exceptions import register_exception_handlers
from app.core.lifecycle import lifespan
from app.core.logging import configure_logging
from app.core.rate_limit import RateLimiter

logger = logging.getLogger(__name__)

_LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1", "[::1]"}
_SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
}

# Paths exempt from rate limiting: liveness probes must always answer.
_RATE_LIMIT_EXEMPT_PATHS = frozenset({"/api/v1/health"})


class HostValidationMiddleware(BaseHTTPMiddleware):
    """Reject requests whose Host header is not a loopback name.

    This blocks DNS-rebinding attempts where a remote page resolves to
    127.0.0.1 and tries to talk to the local API.
    """

    def __init__(self, app, allowed_hosts: set[str]) -> None:  # type: ignore[no-untyped-def]
        super().__init__(app)
        self._allowed = allowed_hosts

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        host = (request.headers.get("host") or "").rsplit(":", 1)[0].lower()
        # IPv6 hosts are bracketed in the Host header.
        if host.startswith("[") and not host.endswith("]"):
            host += "]"
        if host not in self._allowed:
            return JSONResponse(
                status_code=400,
                content={"error": {"code": "bad_host", "message": "Invalid Host header"}},
            )
        return await call_next(request)


class RequestSizeLimitMiddleware(BaseHTTPMiddleware):
    """Reject declared-oversize bodies before they reach route handlers."""

    def __init__(self, app, max_bytes: int) -> None:  # type: ignore[no-untyped-def]
        super().__init__(app)
        self._max_bytes = max_bytes

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        content_length = request.headers.get("content-length")
        if content_length is not None:
            try:
                declared = int(content_length)
            except ValueError:
                return JSONResponse(
                    status_code=400,
                    content={"error": {"code": "bad_request", "message": "Invalid Content-Length"}},
                )
            if declared > self._max_bytes:
                return JSONResponse(
                    status_code=413,
                    content={
                        "error": {
                            "code": "payload_too_large",
                            "message": f"Request exceeds {self._max_bytes} bytes",
                        }
                    },
                )
        return await call_next(request)


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Apply per-client sliding-window limits and return a deterministic 429."""

    def __init__(self, app, limiter: RateLimiter) -> None:  # type: ignore[no-untyped-def]
        super().__init__(app)
        self._limiter = limiter

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        if request.url.path in _RATE_LIMIT_EXEMPT_PATHS:
            return await call_next(request)
        peer = request.client.host if request.client else None
        key = self._limiter.client_key(peer)
        allowed, retry_after = self._limiter.check(key, request.method)
        if not allowed:
            response = JSONResponse(
                status_code=429,
                content={
                    "error": {"code": "rate_limited", "message": "Too many requests; slow down"}
                },
            )
            response.headers["Retry-After"] = str(int(retry_after) + 1)
            return response
        return await call_next(request)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        request_id = request.headers.get("x-request-id") or uuid.uuid4().hex
        started = time.perf_counter()
        response = await call_next(request)
        for name, value in _SECURITY_HEADERS.items():
            response.headers.setdefault(name, value)
        response.headers["X-Request-ID"] = request_id
        duration_ms = (time.perf_counter() - started) * 1000
        logger.info(
            "request method=%s path=%s status=%s duration_ms=%.1f request_id=%s",
            request.method,
            request.url.path,
            response.status_code,
            duration_ms,
            request_id,
            extra={
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "status": response.status_code,
                "duration_ms": round(duration_ms, 1),
            },
        )
        return response


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level, json_output=settings.log_json)

    app = FastAPI(
        title="AEGIS Local API",
        version=settings.version,
        lifespan=lifespan,
        docs_url="/api/docs" if settings.environment != "production" else None,
        redoc_url=None,
        openapi_url="/api/openapi.json" if settings.environment != "production" else None,
    )
    app.state.settings = settings

    allowed_hosts = set(_LOOPBACK_HOSTS)
    if settings.environment == "test":
        allowed_hosts.add("testserver")

    app.add_middleware(
        SecurityHeadersMiddleware,
    )
    app.add_middleware(
        RequestSizeLimitMiddleware,
        max_bytes=settings.max_upload_mb * 1024 * 1024,
    )
    if settings.rate_limit_per_minute > 0:
        app.state.rate_limiter = RateLimiter(
            per_minute=settings.rate_limit_per_minute,
            writes_per_minute=settings.rate_limit_writes_per_minute,
        )
        app.add_middleware(RateLimitMiddleware, limiter=app.state.rate_limiter)
    app.add_middleware(HostValidationMiddleware, allowed_hosts=allowed_hosts)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "X-AEGIS-Token", "Authorization", "X-Request-ID"],
        # Content-Disposition must be readable by the webview so the masked
        # download can use the server-chosen filename; it is not CORS-safelisted.
        expose_headers=["X-Request-ID", "Content-Disposition"],
        max_age=600,
    )

    register_exception_handlers(app)

    app.include_router(health.router, prefix="/api/v1")
    app.include_router(audit.router, prefix="/api/v1")
    app.include_router(diagnostics.router, prefix="/api/v1")
    app.include_router(agents.router, prefix="/api/v1")
    app.include_router(task_history.router, prefix="/api/v1")
    app.include_router(workspaces.router, prefix="/api/v1")
    app.include_router(documents.router, prefix="/api/v1")
    app.include_router(intelligence.router, prefix="/api/v1")
    app.include_router(privacy.router, prefix="/api/v1")
    app.include_router(privacy.reveal_router, prefix="/api/v1")
    app.include_router(privacy.status_router, prefix="/api/v1")
    app.include_router(company_terms.router, prefix="/api/v1")
    app.include_router(policy.router, prefix="/api/v1")
    app.include_router(approvals.router, prefix="/api/v1")
    app.include_router(providers.router, prefix="/api/v1")
    app.include_router(egress.router, prefix="/api/v1")
    app.include_router(results.router, prefix="/api/v1")
    if os.getenv("AEGIS_SERVE_WEB") == "true" and settings.dev_mode:
        app.mount("/assets", StaticFiles(directory="/app/web/assets"), name="web-assets")

        @app.get("/", include_in_schema=False)
        def web_index() -> FileResponse:
            return FileResponse("/app/web/index.html", headers={
                "Content-Security-Policy": (
                    "default-src 'none'; script-src 'self'; style-src 'self'; "
                    "img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; "
                    "form-action 'none'; base-uri 'none'"
                )
            })

    return app


app = create_app()
