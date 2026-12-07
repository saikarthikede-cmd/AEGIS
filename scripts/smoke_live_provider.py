"""Live provider smoke test (G4) — sends exactly ONE synthetic request to Groq.

Prerequisites (all verified green before running):
  - A Groq API key is stored in Windows Credential Manager under
    ``aegis:provider:groq:api-key`` (written via the app; never on disk).
  - The owner has explicitly approved the first live request (G4).

What this does, in order:
  1. Builds an isolated app instance (temporary data dir) with
     ``external_egress_enabled=True`` for THIS RUN ONLY. Nothing is persisted,
     and the repository/config default stays ``false``.
  2. Confirms the credential is present (prints a boolean only).
  3. Registers a throwaway Ed25519 key that stands in for the Tauri desktop key.
  4. Creates a Controlled External workspace with SYNTHETIC content and a stub
     embedder. Retrieval ranking is irrelevant here and is covered by the offline
     suite; the egress path, gateway, credential store and adapter are all real.
  5. Builds the exact sanitized preview, signs the challenge, approves it.
  6. Executes ONCE: the gateway re-runs policy, verifies the approval, reads the
     real credential, and performs the real HTTPS call to Groq.
  7. Fetches the encrypted brokered result and prints a short, redaction-safe
     summary plus metadata-only audit events.

The raw key is never printed, logged, persisted or placed in the payload.

Usage:
  python scripts/smoke_live_provider.py --check   # presence only
  python scripts/smoke_live_provider.py           # full live smoke (one request)
"""

from __future__ import annotations

import base64
import hashlib
import math
import sys
import tempfile
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.api.routes import approvals
from app.audit_engine.models import AuditEvent
from app.config import Settings
from app.local_intelligence.service import build_workspace_index
from app.main import create_app
from app.provider_gateway.credentials import CredentialError, default_credential_store

# The provider may return non-ASCII punctuation; keep the console from crashing.
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

CREDENTIAL_NAME = "aegis:provider:groq:api-key"
# The name the credential store actually writes. Windows Credential Manager is
# case-sensitive; a key added by hand (or by an older build) may use a different
# spelling. The smoke test reconciles either spelling, then restores state.
LEGACY_CREDENTIAL_NAMES = ("AEGIS:provider:groq", "Aegis:provider:groq")

SYNTHETIC_DOC = (
    b"# Platform Architecture\n\n"
    b"The service uses a queue-backed autoscaler with short-lived worker certificates.\n"
    b"Contact the platform owner at owner@example.com for access.\n"
    b"A test credential AKIAIOSFODNN7EXAMPLE must be redacted before any egress.\n"
)

RAW_VALUES = ("owner@example.com", "AKIAIOSFODNN7EXAMPLE")


class StubEmbedder:
    model_name = "live-smoke-stub"
    dimension = 64

    def _embed(self, text: str) -> list[float]:
        vector = [0.0] * self.dimension
        for word in text.lower().split():
            idx = int.from_bytes(hashlib.sha256(word.encode()).digest()[:4], "big") % self.dimension
            vector[idx] += 1.0
        norm = math.sqrt(sum(x * x for x in vector))
        return [x / norm for x in vector] if norm else vector

    def embed_passages(self, texts: list[str]) -> list[list[float]]:
        return [self._embed(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed(text)

    def count_tokens(self, text: str) -> int:
        return max(1, len(text.split()))


def _has_credential() -> bool:
    """True if the canonical name or a hand-added equivalent exists (no writes)."""
    store = default_credential_store()
    try:
        for name in (CREDENTIAL_NAME, *LEGACY_CREDENTIAL_NAMES):
            if store.get(name):
                return True
    except CredentialError:
        return False
    return False


def _resolve_credential() -> tuple[str | None, bool]:
    """Return (credential_value, created_temporary_copy).

    Looks for the canonical name first. If absent, reads a hand-added entry and
    creates the canonical name transiently, returning True so the caller removes
    it afterward. The value is never printed.
    """
    store = default_credential_store()
    try:
        canonical = store.get(CREDENTIAL_NAME)
        if canonical:
            return canonical, False
        for legacy in LEGACY_CREDENTIAL_NAMES:
            value = store.get(legacy)
            if value:
                store.set(CREDENTIAL_NAME, value)
                return value, True
    except CredentialError:
        return None, False
    return None, False


def main() -> int:
    check_only = "--check" in sys.argv

    if check_only:
        present = _has_credential()
        print(f"credential_present={present} (value never shown)")
        return 0 if present else 2

    credential, created_temp = _resolve_credential()
    print(f"credential_present={credential is not None} (value never shown)")
    print(f"temporary_canonical_copy={'created' if created_temp else 'not needed'}")
    if not credential:
        print("ABORT: no Groq credential found in Windows Credential Manager.")
        return 2

    # Stand-in for the Tauri desktop approval key.
    approvals._get_embedder = lambda _settings: StubEmbedder()  # type: ignore[assignment]

    with tempfile.TemporaryDirectory(prefix="aegis-live-smoke-") as tmp:
        settings = Settings(
            environment="test",
            dev_mode=False,
            data_dir=Path(tmp) / "data",
            operating_mode="controlled_external",
            log_level="WARNING",
            external_egress_enabled=True,  # THIS RUN ONLY
            _env_file=None,
        )
        app = create_app(settings)
        with TestClient(app) as client:
            client.headers.update({"X-AEGIS-Token": app.state.api_token})

            workspace = client.post(
                "/api/v1/workspaces",
                json={
                    "name": "Live Smoke",
                    "mode": "controlled_external",
                    "classification": "internal",
                },
            ).json()
            uploaded = client.post(
                f"/api/v1/workspaces/{workspace['id']}/documents",
                files={"file": ("architecture.txt", SYNTHETIC_DOC, "text/plain")},
            ).json()
            parsed = client.post(
                f"/api/v1/workspaces/{workspace['id']}/documents/{uploaded['id']}/parse"
            )
            if parsed.json()["status"] != "parsed":
                raise SystemExit(f"parse failed: {parsed.text}")

            session = app.state.db.session_factory()
            build_workspace_index(
                session, workspace["id"], blobs=app.state.blobs, embedder=StubEmbedder()
            )
            session.close()

            key = Ed25519PrivateKey.generate()
            public_b64 = base64.b64encode(
                key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
            ).decode()
            reg = client.post("/api/v1/approvals/desktop-key", json={"public_key": public_b64})
            if reg.status_code != 204:
                raise SystemExit(f"desktop-key registration failed: {reg.status_code} {reg.text}")

            preview_resp = client.post(
                "/api/v1/approvals/preview",
                json={
                    "workspace_id": workspace["id"],
                    "query": "queue autoscaler architecture",
                    "provider": "groq",
                    "agent": "architecture_analysis",
                    "task": "architecture review",
                    "limit": 4,
                    "max_tokens": 256,
                    "completion_tokens": 4096,
                },
            )
            if preview_resp.status_code != 200:
                raise SystemExit(f"preview failed: {preview_resp.status_code} {preview_resp.text}")
            preview = preview_resp.json()
            payload = preview["payload"]

            leaked = [value for value in RAW_VALUES if value in payload]
            print(f"egress_enabled={preview['egress_enabled']}")
            print(f"policy={preview['policy']['decision']} reason={preview['policy']['reason']}")
            print(f"payload_hash={preview['payload_hash']}")
            print(f"raw_values_in_payload={leaked or 'none'}")
            if leaked:
                raise SystemExit("ABORT: raw synthetic value reached the payload")
            if not preview["approval_required"] or not preview["approval_id"]:
                raise SystemExit("ABORT: preview not approvable (policy denied)")

            signature = base64.b64encode(
                key.sign(base64.b64decode(preview["challenge_b64"]))
            ).decode()
            approved = client.post(
                f"/api/v1/approvals/{preview['approval_id']}/approve",
                json={"signature_b64": signature},
            )
            if approved.status_code != 200:
                raise SystemExit(f"approve failed: {approved.status_code} {approved.text}")
            print(f"approval_decision={approved.json()['decision']}")

            execution = client.post(f"/api/v1/approvals/{preview['approval_id']}/execute")
            if execution.status_code != 200:
                raise SystemExit(
                    f"LIVE EXECUTE FAILED: {execution.status_code} {execution.text}"
                )
            run = execution.json()
            print(f"execute_status={run['status']}")
            print(f"leak_categories={run['leak_categories']}")
            print(f"injection_signals={run['injection_signals']}")

            result = client.get(
                f"/api/v1/workspaces/{workspace['id']}/results/{run['result_id']}"
            ).json()
            text = str(result.get("text", ""))
            print(f"provider={result.get('provider')} model={result.get('model')}")
            print(f"response_chars={len(text)}")
            print("response_excerpt:")
            print(text[:400])

            session = app.state.db.session_factory()
            live_events = ("provider.request_started", "provider.response_received")
            events = list(
                session.execute(
                    select(AuditEvent)
                    .where(AuditEvent.event_type.in_(live_events))
                    .order_by(AuditEvent.seq.asc())
                ).scalars()
            )
            for event in events:
                payload_json = event.payload_json
                contains_raw = any(value in payload_json for value in RAW_VALUES)
                revision = event.payload()
                print(
                    f"audit event={event.event_type} "
                    f"raw_content={contains_raw} usage={revision.get('usage')}"
                )
            session.close()

    print()
    print("LIVE PROVIDER SMOKE PASSED (one request; egress enabled for this run only)")
    if created_temp:
        try:
            default_credential_store().delete(CREDENTIAL_NAME)
            print("temporary canonical credential copy removed")
        except CredentialError:
            print("WARNING: could not remove temporary canonical credential copy")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
