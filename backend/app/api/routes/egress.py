"""External-sending control routes (user-controlled egress).

Any user of the app may switch sending on or off. Turning it **on** requires a
signature from the desktop shell over a freshly issued single-use challenge (the
shell shows a native confirmation first). Turning it **off** is immediate. Every
change is recorded as a metadata-only audit event.
"""

from __future__ import annotations

import base64
import time

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field

from app.api.dependencies import SessionDep, SettingsDep, require_token
from app.audit_engine.service import record_event
from app.core import app_settings
from app.core.egress_control import (
    challenge_is_current,
    new_challenge,
    verify_egress_signature,
)
from app.core.exceptions import AegisError

router = APIRouter(
    prefix="/egress",
    tags=["egress"],
    dependencies=[Depends(require_token)],
)

_CHALLENGE_STATE_ATTR = "egress_enable_challenge"


class EgressStatusOut(BaseModel):
    enabled: bool
    user_controlled: bool


class EgressChallengeOut(BaseModel):
    challenge_b64: str


class EnableEgressIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    signature_b64: str = Field(min_length=80, max_length=128)


def _conflict(code: str, message: str) -> AegisError:
    error = AegisError(message)
    error.code = code
    error.status_code = 409
    return error


def _forbidden(code: str, message: str) -> AegisError:
    error = AegisError(message)
    error.code = code
    error.status_code = 403
    return error


@router.get("", response_model=EgressStatusOut)
def get_egress(settings: SettingsDep, session: SessionDep) -> EgressStatusOut:
    return EgressStatusOut(
        enabled=app_settings.effective_egress_enabled(settings, session),
        user_controlled=settings.egress_user_controlled,
    )


@router.post("/challenge", response_model=EgressChallengeOut)
def create_egress_challenge(request: Request, settings: SettingsDep) -> EgressChallengeOut:
    """Issue a single-use challenge the shell signs to switch sending on."""
    if not settings.egress_user_controlled:
        raise _conflict(
            "egress_not_user_controlled",
            "Sending is not user-controlled in this build.",
        )
    challenge = new_challenge()
    setattr(request.app.state, _CHALLENGE_STATE_ATTR, challenge)
    return EgressChallengeOut(
        challenge_b64=base64.b64encode(challenge.canonical_bytes(action="on")).decode("ascii")
    )


@router.post("/enable", response_model=EgressStatusOut)
def enable_egress(
    payload: EnableEgressIn,
    request: Request,
    settings: SettingsDep,
    session: SessionDep,
) -> EgressStatusOut:
    """Turn sending on, but only with a valid signature over the issued challenge."""
    if not settings.egress_user_controlled:
        raise _conflict(
            "egress_not_user_controlled",
            "Sending is not user-controlled in this build.",
        )
    challenge = getattr(request.app.state, _CHALLENGE_STATE_ATTR, None)
    if challenge is None or not challenge_is_current(challenge, time.time()):
        raise _conflict(
            "egress_challenge_invalid",
            "Request a new confirmation challenge.",
        )
    public_key = getattr(request.app.state, "desktop_approval_public_key", None)
    if not public_key:
        raise _forbidden(
            "desktop_approval_not_registered",
            "The desktop confirmation channel is unavailable.",
        )
    try:
        verify_egress_signature(
            public_key_b64=public_key,
            signature_b64=payload.signature_b64,
            challenge=challenge,
        )
    except ValueError as exc:
        raise _forbidden("egress_signature_invalid", "Confirmation signature is invalid.") from exc

    # Single use: consume the challenge so it cannot be replayed.
    setattr(request.app.state, _CHALLENGE_STATE_ATTR, None)
    app_settings.set_user_egress_enabled(session, enabled=True)
    record_event(session, "egress.enabled", payload={"source": "settings"})
    session.commit()
    return EgressStatusOut(enabled=True, user_controlled=settings.egress_user_controlled)


@router.post("/disable", response_model=EgressStatusOut)
def disable_egress(
    settings: SettingsDep,
    session: SessionDep,
    request: Request,
) -> EgressStatusOut:
    """Turn sending off immediately; no signature required (fails closed)."""
    if not settings.egress_user_controlled:
        raise _conflict(
            "egress_not_user_controlled",
            "Sending is not user-controlled in this build.",
        )
    setattr(request.app.state, _CHALLENGE_STATE_ATTR, None)
    app_settings.set_user_egress_enabled(session, enabled=False)
    record_event(session, "egress.disabled", payload={"source": "settings"})
    session.commit()
    return EgressStatusOut(enabled=False, user_controlled=settings.egress_user_controlled)
