"""User-controlled external egress with a native, single-use confirmation.

Any user of the app may switch sending on/off in Settings. Turning it *on*
requires the desktop shell to sign a freshly issued challenge with the same
ephemeral Ed25519 key used for disclosure approvals, after a native Windows
confirmation. Turning it off needs no signature (fails closed quickly).

The challenge is held in memory only, is single-use, and expires quickly. The
backend verifies the signature against the registered desktop public key before
persisting the choice.
"""

from __future__ import annotations

import json
import secrets
import time
from dataclasses import dataclass

from app.provider_gateway.approval_signatures import verify_approval_signature

CHALLENGE_VERSION = 1
CHALLENGE_TTL_SECONDS = 120


@dataclass(frozen=True)
class EgressChallenge:
    nonce: str
    issued_at: float
    expires_at: float

    def canonical_bytes(self, *, action: str) -> bytes:
        data = {
            "version": CHALLENGE_VERSION,
            "purpose": "egress_control",
            "action": action,
            "nonce": self.nonce,
            "issued_at": self.issued_at,
            "expires_at": self.expires_at,
        }
        return json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")


def new_challenge(now: float | None = None) -> EgressChallenge:
    issued = now if now is not None else time.time()
    return EgressChallenge(
        nonce=secrets.token_hex(16),
        issued_at=issued,
        expires_at=issued + CHALLENGE_TTL_SECONDS,
    )


def challenge_is_current(challenge: EgressChallenge, now: float | None = None) -> bool:
    moment = now if now is not None else time.time()
    return moment <= challenge.expires_at


def verify_egress_signature(
    *,
    public_key_b64: str,
    signature_b64: str,
    challenge: EgressChallenge,
) -> None:
    """Raise ValueError if the signature does not prove this challenge."""
    verify_approval_signature(
        public_key_b64, signature_b64, challenge.canonical_bytes(action="on")
    )
