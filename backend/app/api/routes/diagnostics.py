"""Local diagnostics endpoint.

Returns the same redacted snapshot as the ``aegis-diagnostics`` CLI so the desktop
UI (or a support workflow) can capture it without shell access. Local-only: the
response is never transmitted anywhere by AEGIS.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.dependencies import SessionDep, SettingsDep, require_token
from app.core.diagnostics import collect_diagnostics

router = APIRouter(
    prefix="/diagnostics",
    tags=["system"],
    dependencies=[Depends(require_token)],
)


@router.get("")
def get_diagnostics(settings: SettingsDep, session: SessionDep) -> dict[str, object]:
    return collect_diagnostics(settings, session)
