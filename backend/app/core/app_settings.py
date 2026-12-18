"""Application settings service.

The one function that decides whether external sending is on —
:func:`effective_egress_enabled` — lives here and is used everywhere (gateway,
preview route, provider status, diagnostics). User egress choice is stored in
SQLite (metadata only); it is never a secret.
"""

from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.core.settings_models import EGRESS_USER_ENABLED_KEY, AppSetting, utcnow

logger = logging.getLogger(__name__)

_TRUE = "true"
_FALSE = "false"


def _read(session: Session, key: str) -> str | None:
    row = session.execute(
        select(AppSetting).where(AppSetting.key == key)
    ).scalar_one_or_none()
    return row.value if row is not None else None


def user_egress_enabled(session: Session) -> bool:
    """The stored user choice; defaults to off."""
    return _read(session, EGRESS_USER_ENABLED_KEY) == _TRUE


def set_user_egress_enabled(session: Session, *, enabled: bool) -> None:
    """Persist the user's egress choice. Caller owns commit and audit."""
    value = _TRUE if enabled else _FALSE
    row = session.execute(
        select(AppSetting).where(AppSetting.key == EGRESS_USER_ENABLED_KEY)
    ).scalar_one_or_none()
    if row is None:
        session.add(
            AppSetting(key=EGRESS_USER_ENABLED_KEY, value=value, updated_at=utcnow())
        )
    else:
        row.value = value
        row.updated_at = utcnow()
    session.flush()


def effective_egress_enabled(settings: Settings, session: Session) -> bool:
    """Single source of truth for whether sending is currently allowed.

    When ``egress_user_controlled`` is set (release builds), the stored user
    choice wins; otherwise the configuration value is used as before.
    """
    if settings.egress_user_controlled:
        return user_egress_enabled(session)
    return settings.external_egress_enabled
