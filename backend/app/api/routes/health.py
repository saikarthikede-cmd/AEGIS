"""Health and readiness endpoints.

``/health`` is the only unauthenticated route and intentionally exposes no
filesystem paths, secrets or document data.
"""

from __future__ import annotations

import time
from typing import Literal

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel
from sqlalchemy import text

from app.version import build_commit

router = APIRouter(tags=["system"])


class HealthChecks(BaseModel):
    database: Literal["ok", "failed"]
    keyring: Literal["ok", "failed"]


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    service: str
    version: str
    commit: str
    operating_mode: str
    uptime_seconds: float
    checks: HealthChecks


@router.get("/health", response_model=HealthResponse)
def health(request: Request, response: Response) -> HealthResponse:
    checks = {"database": "ok", "keyring": "ok"}

    try:
        with request.app.state.db.engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except Exception:  # noqa: BLE001 - health must never raise
        checks["database"] = "failed"

    try:
        if len(request.app.state.keyring.master_key()) != 32:
            checks["keyring"] = "failed"
    except Exception:  # noqa: BLE001
        checks["keyring"] = "failed"

    healthy = all(value == "ok" for value in checks.values())
    if not healthy:
        response.status_code = 503

    return HealthResponse(
        status="ok" if healthy else "degraded",
        service=request.app.state.settings.app_name,
        version=request.app.state.settings.version,
        commit=build_commit(),
        operating_mode=request.app.state.settings.operating_mode,
        uptime_seconds=round(time.monotonic() - request.app.state.started_at, 3),
        checks=HealthChecks(**checks),
    )
