"""Tauri-mediated approval proof verification (Ed25519).

The private key remains inside the Tauri process. The webview receives only the
public key and a signature for a single approval challenge; it cannot forge a
new approval by calling the local HTTP API alone.
"""

from __future__ import annotations

import base64
import hashlib
import json

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from app.provider_gateway.approval_models import Approval

APPROVAL_PROOF_VERSION = 1


def approval_challenge(approval: Approval) -> bytes:
    """Canonical bytes the desktop shell signs after explicit user action."""
    data = {
        "version": APPROVAL_PROOF_VERSION,
        "approval_id": approval.id,
        "nonce": approval.nonce,
        "workspace_id": approval.workspace_id,
        "workspace_mode": approval.workspace_mode,
        "classification": approval.classification,
        "provider": approval.provider,
        "agent": approval.agent,
        "task": approval.task,
        "policy_version": approval.policy_version,
        "payload_hash": approval.payload_hash,
        "expires_at": approval.expires_at.isoformat(),
    }
    return json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")


def verify_approval_signature(public_key_b64: str, signature_b64: str, message: bytes) -> str:
    """Verify Ed25519 proof and return SHA-256 of signature for metadata audit."""
    try:
        public_key = Ed25519PublicKey.from_public_bytes(
            base64.b64decode(public_key_b64, validate=True)
        )
        signature = base64.b64decode(signature_b64, validate=True)
        public_key.verify(signature, message)
    except (ValueError, InvalidSignature) as exc:
        raise ValueError("approval_signature_invalid") from exc
    return hashlib.sha256(signature).hexdigest()
