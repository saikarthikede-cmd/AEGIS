"""Per-provider model selection.

The model id is editable in Settings and stored in SQLite (metadata only). The
default comes from the provider catalog. If a stored model is present it wins.
"""

from __future__ import annotations

import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.core.settings_models import AppSetting, utcnow
from app.provider_gateway.catalog import get_spec

_MODEL_KEY_PREFIX = "provider_model:"
_MODEL_MAX_LEN = 120
# Model ids are conservative: letters, digits and a small punctuation set.
_MODEL_SAFE = re.compile(r"^[A-Za-z0-9._:/@+-]{1,120}$")


def _key(provider: str) -> str:
    return f"{_MODEL_KEY_PREFIX}{provider}"


def valid_model_name(model: str) -> bool:
    return bool(_MODEL_SAFE.fullmatch((model or "").strip()))


def provider_model(session: Session, provider: str) -> str:
    """Resolve the model id for ``provider``: stored override, else catalog default."""
    spec = get_spec(provider)
    if spec is None:
        raise ValueError("provider_not_allowlisted")
    row = session.execute(
        select(AppSetting).where(AppSetting.key == _key(provider))
    ).scalar_one_or_none()
    if row is not None and valid_model_name(row.value):
        return row.value
    return spec.default_model


def set_provider_model(session: Session, provider: str, model: str) -> None:
    """Persist a model override. Caller owns commit/audit."""
    if get_spec(provider) is None:
        raise ValueError("provider_not_allowlisted")
    cleaned = (model or "").strip()
    if not valid_model_name(cleaned):
        raise ValueError("invalid_model_name")
    row = session.execute(
        select(AppSetting).where(AppSetting.key == _key(provider))
    ).scalar_one_or_none()
    if row is None:
        session.add(AppSetting(key=_key(provider), value=cleaned, updated_at=utcnow()))
    else:
        row.value = cleaned
        row.updated_at = utcnow()
    session.flush()


def reasoning_effort_for(settings: Settings, provider: str) -> str | None:
    """Provider-appropriate reasoning-effort hint (only Groq uses it here)."""
    spec = get_spec(provider)
    if spec is not None and spec.supports_reasoning_effort:
        return settings.groq_reasoning_effort or None
    return None
