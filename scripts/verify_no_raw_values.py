"""Prove that a full AEGIS flow leaves no raw planted value on disk or in logs.

This is a release-verification tool, not a unit test. It drives the real backend
against a temporary data directory with a mock provider (never the network),
using made-up secrets, then searches:

* every log record emitted during the run,
* the SQLite file bytes (metadata database),
* every file in the encrypted blob directory,
* every audit-event row (raw JSON payload column),

for each planted raw secret and for a distinctive run of raw document text. It
fails (non-zero exit) if any planted value appears in any of those places. This
demonstrates the invariant that secrets live only inside encrypted blobs and are
never written to SQLite, logs or audit in the clear.

Run from the repository root:

    .\\.venv\\Scripts\\python.exe scripts\\verify_no_raw_values.py

It is also imported by ``backend/tests/security/test_no_raw_values.py`` so the
same check runs in CI.

Before scanning the real flow the tool runs a **self-test**: it plants a known
sentinel value in a log file and confirms the scanner flags it, and confirms a
clean file is not flagged. This means a "PASS" cannot be the result of a scanner
that silently finds nothing (or flags everything).
"""

from __future__ import annotations

import base64
import hashlib
import io
import logging
import math
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import httpx
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

# Planted values are obviously fake but exercise the real detectors.
RAW_PASSWORD = "Winter@2026-Verify"
RAW_AWS = "AKIAIOSFODNN7EXAMPLE"
RAW_EMAIL = "verify.owner@example.test"
RAW_PRIVATE_IP = "192.168.77.42"
RAW_CARD = "4111111111111111"
# A distinctive substring of raw document prose that must never be stored in the
# clear outside the encrypted blobs (proves document text is not leaked either).
RAW_PROSE = "queue-depth autoscaling threshold marker ZQ17"
# v1.2 planted values (Part C1). Each is made up and unique to this tool.
RAW_PERSON = "Asha Verma"  # a name the model/list catches
RAW_COMPANY = "Verify Zephyr Holdings"  # a company word registered by this tool
RAW_HIDDEN = "Zephyrphrase Hidden Marker"  # a phrase the user hides via extra_masks
RAW_UNMATCHED = "Zephyrphrase Not Present Anywhere"  # a hide that finds nothing
RAW_REVEAL = "verify.reveal.target@example.test"  # an email revealed via the reveal route
# A sentinel used only by the self-test to prove the scanner detects a planted
# value. It must never appear in the real flow.
SELF_TEST_SENTINEL = "AEGIS-SELFTEST-PLANTED-SECRET-9f3c2b7a"


class FakeEmbedder:
    """Deterministic embedder so the tool needs no model download."""

    model_name = "verify-embedder"
    dimension = 32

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


@dataclass
class ScanResult:
    ok: bool
    leaks: list[str] = field(default_factory=list)


def _scan_bytes(label: str, data: bytes, needles: dict[str, bytes]) -> list[str]:
    leaks: list[str] = []
    for name, needle in needles.items():
        if needle and needle in data:
            leaks.append(f"{name} found in {label}")
    return leaks


def self_test() -> list[str]:
    """Prove the scanner works before trusting a clean result.

    Plants a known sentinel in a log file and asserts it is flagged, and asserts
    a file without it is not flagged. Returns a list of failure descriptions
    (empty when the scanner behaves correctly).
    """
    failures: list[str] = []
    needles = {"self-test sentinel": SELF_TEST_SENTINEL.encode("utf-8")}

    with tempfile.TemporaryDirectory(prefix="aegis-selftest-") as tmp:
        root = Path(tmp)
        planted = root / "planted.log"
        planted.write_text(
            f"2026-01-01 INFO normal line\n2026-01-01 DEBUG value={SELF_TEST_SENTINEL}\n",
            encoding="utf-8",
        )
        clean = root / "clean.log"
        clean.write_text("2026-01-01 INFO nothing sensitive here\n", encoding="utf-8")

        planted_hits = _scan_bytes(
            "planted log file", planted.read_bytes(), needles
        )
        clean_hits = _scan_bytes("clean log file", clean.read_bytes(), needles)

    if not planted_hits:
        failures.append("self-test FAILED: scanner did not flag the planted sentinel")
    if clean_hits:
        failures.append("self-test FAILED: scanner flagged a clean file")
    return failures


def _provision_name_model(data_dir: Path) -> Path:
    """Provision the bundled spaCy name model for the verification run.

    Fails (raises) when spaCy/the model is not installed: a "PASS" from this tool
    must always cover name detection, so a run without the model is an error, not a
    silently-reduced check.
    """
    try:
        import en_core_web_md  # type: ignore[import-not-found]
    except ImportError as exc:
        raise RuntimeError(
            "en_core_web_md is not installed; install project dependencies so the "
            "raw-value scan covers name detection"
        ) from exc
    from app.privacy_engine.name_model import provision_name_model

    source = Path(en_core_web_md.__file__).parent / "en_core_web_md-3.8.0"
    if not source.is_dir():
        raise RuntimeError(
            f"en_core_web_md package data not found at {source}; cannot verify names"
        )
    target = data_dir / "models" / "spacy"
    provision_name_model(source, target)
    return target


def run_flow_and_scan(data_dir: Path) -> ScanResult:
    """Run the flow against ``data_dir`` and return which planted values leaked."""
    from fastapi.testclient import TestClient

    from app.api.routes import approvals, intelligence
    from app.config import Settings
    from app.core.app_settings import set_user_egress_enabled
    from app.main import create_app
    from app.provider_gateway.credentials import InMemoryCredentialStore
    from app.provider_gateway.execution import execute_approved_preview
    from app.provider_gateway.openai_compatible import OpenAICompatibleProvider
    from app.provider_gateway.preview_service import read_pending_payload
    from app.workspace.models import Workspace as WorkspaceModel

    name_model = _provision_name_model(data_dir)
    settings = Settings(
        environment="test",
        dev_mode=False,
        data_dir=data_dir,
        operating_mode="strict_local",
        external_egress_enabled=True,
        log_level="DEBUG",
        name_detection_enabled=True,
        name_model_cache=name_model,
        _env_file=None,
    )
    app = create_app(settings)

    # Capture every log record the run produces, in addition to normal stderr.
    log_stream = io.StringIO()
    handler = logging.StreamHandler(log_stream)
    root_logger = logging.getLogger()
    root_logger.addHandler(handler)
    original_approval_embedder = approvals._get_embedder
    original_intelligence_embedder = intelligence._embedder
    import app.provider_gateway.execution as execution

    original_provider_getter = execution.get_provider
    provider_received: list[bytes] = []

    def provider_handler(request: httpx.Request) -> httpx.Response:
        provider_received.append(request.content)
        # Echo the first complete AEGIS token so restore has something to resolve
        # to a real local value (D7). The token is safe by construction.
        import re as _re

        body = request.content.decode("utf-8")
        tokens = _re.findall(r"\[\[AEGIS:TOKEN:[0-9a-f]{32}\]\]", body)
        # Echo all complete payload tokens so the verifier proves restore for a
        # person name and an email; complete tokens are safe by construction.
        references = " ".join(tokens)
        reference = f" Local references: {references}." if references else ""
        answer = "Synthetic verification answer." + reference
        return httpx.Response(
            200,
            json={
                "model": "verify-mock",
                "choices": [{"message": {"content": answer}}],
                "usage": {"total_tokens": 8},
            },
        )

    mock_provider = OpenAICompatibleProvider(
        name="groq", transport=httpx.MockTransport(provider_handler)
    )

    document_body = (
        "# Platform Architecture (synthetic)\n"
        f"Deployment uses a {RAW_PROSE}.\n"
        f"password: {RAW_PASSWORD}\n"
        f"contact {RAW_EMAIL}; internal host {RAW_PRIVATE_IP}\n"
        f"AWS key {RAW_AWS}; card {RAW_CARD}.\n"
        f"Reviewer {RAW_PERSON} flagged {RAW_COMPANY} and hid {RAW_HIDDEN}.\n"
        f"Reveal target {RAW_REVEAL} is stored.\n"
    ).encode()

    try:
        with TestClient(app) as client:
            client.headers.update({"X-AEGIS-Token": app.state.api_token})
            # Route the embedder to the deterministic stub everywhere.
            approvals._get_embedder = lambda _: FakeEmbedder()  # type: ignore[assignment]
            intelligence._embedder = lambda _: FakeEmbedder()  # type: ignore[assignment]
            execution.get_provider = lambda _name: mock_provider  # type: ignore[assignment]

            workspace = client.post(
                "/api/v1/workspaces",
                json={
                    "name": "Verify No Raw Values",
                    "mode": "controlled_external",
                    "classification": "internal",
                },
            ).json()
            wid = workspace["id"]
            assert wid, f"workspace creation failed: {workspace}"
            uploaded = client.post(
                f"/api/v1/workspaces/{wid}/documents",
                files={"file": ("verify.txt", document_body, "text/plain")},
            ).json()
            document_id = uploaded["id"]
            assert document_id, f"upload failed: {uploaded}"
            parsed = client.post(f"/api/v1/workspaces/{wid}/documents/{document_id}/parse")
            assert parsed.json().get("status") == "parsed", f"parse failed: {parsed.text}"

            from app.local_intelligence.service import build_workspace_index

            session = app.state.db.session_factory()
            index_result = build_workspace_index(
                session, wid, blobs=app.state.blobs, embedder=FakeEmbedder()
            )
            session.close()
            assert index_result["chunk_count"] >= 1, f"index empty: {index_result}"

            # Register a company word so its masking path is exercised too.
            terms = client.post("/api/v1/company-terms", json={"terms": [RAW_COMPANY]})
            assert terms.status_code == 200, f"company terms failed: {terms.text}"

            # Scan + sanitize + preview: exercise every path that touches content.
            scan = client.post(f"/api/v1/workspaces/{wid}/documents/{document_id}/privacy/scan")
            assert scan.status_code == 200, f"scan failed: {scan.text}"
            sanitize = client.post(
                f"/api/v1/workspaces/{wid}/documents/{document_id}/privacy/sanitize"
            )
            assert sanitize.status_code == 200, f"sanitize failed: {sanitize.text}"
            preview = client.post(
                "/api/v1/approvals/preview",
                json={
                    "workspace_id": wid,
                    "query": f"Summarize the design. Also note {RAW_EMAIL} in passing.",
                    "provider": "groq",
                    "agent": "architecture_analysis",
                    "task": "verification",
                },
            )
            assert preview.status_code == 200, f"preview failed: {preview.text}"
            # The payload that would be sent must not carry the raw *secrets*.
            # (Ordinary document prose legitimately appears sanitized in the
            # sources; only secrets/PII must be masked.)
            preview_payload = preview.json()["payload"]
            approval_id = preview.json()["approval_id"]
            assert approval_id, "eligible preview did not create approval"
            for needle in (
                RAW_PASSWORD,
                RAW_AWS,
                RAW_EMAIL,
                RAW_PRIVATE_IP,
                RAW_CARD,
                RAW_PERSON,
                RAW_COMPANY,
                RAW_REVEAL,
            ):
                assert needle not in preview_payload, f"raw value in outbound payload: {needle!r}"

            # v1.2 review controls (Part C1): hide a phrase, attempt an unmatched
            # hide, and unmask one reversible item for this send only.
            items = preview.json()["items"]
            email_item = next((i for i in items if i["category"] == "email"), None)
            assert email_item is not None, f"no email item to unmask: {items}"
            review = client.post(
                "/api/v1/approvals/preview",
                json={
                    "workspace_id": wid,
                    "query": f"Summarize the design. Also note {RAW_EMAIL} in passing.",
                    "provider": "groq",
                    "agent": "architecture_analysis",
                    "task": "verification",
                    "extra_masks": [RAW_HIDDEN, RAW_UNMATCHED],
                    "unmask": [email_item["id"]],
                },
            )
            assert review.status_code == 200, f"review preview failed: {review.text}"
            review_body = review.json()
            approval_id = review_body["approval_id"]
            assert approval_id, "review preview did not create approval"
            # The unmatched hide is reported and the hidden phrase is masked.
            assert RAW_UNMATCHED in review_body["unmatched_masks"]
            assert RAW_HIDDEN not in review_body["payload"]
            # The unmasked item may appear in the approved payload only.
            assert RAW_EMAIL in review_body["payload"]

            # Reveal one reversible token through the local reveal route.
            reveal_item = next(
                (i for i in review_body["items"] if i["category"] == "email"), None
            )
            assert reveal_item is not None
            revealed = client.post(
                f"/api/v1/workspaces/{wid}/privacy/reveal",
                json={"token": reveal_item["id"]},
            )
            assert revealed.status_code == 200, f"reveal failed: {revealed.text}"
            assert revealed.json()["value"] == RAW_EMAIL

            # Approve and execute through the actual gateway, with only the
            # transport replaced by an in-process MockTransport.

            signing_key = Ed25519PrivateKey.generate()
            public_key_bytes = signing_key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
            public_key_b64 = base64.b64encode(public_key_bytes).decode("ascii")
            assert client.post(
                "/api/v1/approvals/desktop-key", json={"public_key": public_key_b64}
            ).status_code == 204
            challenge = base64.b64decode(review_body["challenge_b64"], validate=True)
            signature_b64 = base64.b64encode(signing_key.sign(challenge)).decode("ascii")
            approved = client.post(
                f"/api/v1/approvals/{approval_id}/approve",
                json={"signature_b64": signature_b64},
            )
            assert approved.status_code == 200, f"approve failed: {approved.text}"
            credential_store = InMemoryCredentialStore()
            credential_store.set("aegis:provider:groq:api-key", "mock-only-verify-credential")
            app.state.credentials = credential_store
            session = app.state.db.session_factory()
            workspace_model = session.get(WorkspaceModel, wid)
            assert workspace_model is not None
            set_user_egress_enabled(session, enabled=True)
            session.commit()
            execution_result = execute_approved_preview(
                session,
                workspace=workspace_model,
                approval_id=approval_id,
                blobs=app.state.blobs,
                credentials=credential_store,
                settings=settings.model_copy(update={"external_egress_enabled": True}),
            )
            session.close()
            approved_bytes, _metadata = read_pending_payload(app.state.blobs, wid, approval_id)
            assert provider_received == [approved_bytes], (
                "mock did not receive the exact approved bytes"
            )
            assert execution_result["status"] == "suggested"

            # Restore the stored answer (D7) and confirm the real value comes back
            # only in this response.
            result_id = str(execution_result["result_id"])
            restored = client.get(
                f"/api/v1/workspaces/{wid}/results/{result_id}", params={"restore": "true"}
            )
            assert restored.status_code == 200, f"restore failed: {restored.text}"
            restored_body = restored.json()
            assert restored_body.get("restored_count", 0) >= 1, (
                "restore did not return any real value"
            )
            assert RAW_PERSON in restored_body.get("restored_text", ""), (
                "the made-up person token was not restored in the answer"
            )

            # Second question in the same workspace: the first answer's restored
            # text must not appear in the second payload.
            second_preview = client.post(
                "/api/v1/approvals/preview",
                json={
                    "workspace_id": wid,
                    "query": "Give a second summary of the design.",
                    "provider": "groq",
                    "agent": "architecture_analysis",
                    "task": "verification two",
                },
            )
            assert second_preview.status_code == 200, (
                f"second preview failed: {second_preview.text}"
            )
            assert RAW_EMAIL not in second_preview.json()["payload"], (
                "restored answer leaked into a later payload"
            )

        # Audit rows: read each event's raw payload_json column directly.
        session = app.state.db.session_factory()
        try:
            from app.audit_engine.models import AuditEvent

            audit_text = "\n".join(
                str(row.payload_json) for row in session.query(AuditEvent).all()
            )
        finally:
            session.close()

        # Dispose the engine before reading files so the SQLite handle is released
        # (Windows keeps the file locked until every connection is closed).
        app.state.db.dispose()

        log_text = log_stream.getvalue()
        # Persist the captured records as a log artifact in the isolated data
        # directory, then scan actual log files as well as the in-memory capture.
        log_path = data_dir / "logs" / "verify.log"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log_path.write_text(log_text, encoding="utf-8")
        log_file_bytes = b"".join(
            path.read_bytes() for path in data_dir.rglob("*.log") if path.is_file()
        )
        db_bytes = b"".join(
            path.read_bytes()
            for path in (
                settings.database_path,
                Path(f"{settings.database_path}-wal"),
                Path(f"{settings.database_path}-shm"),
            )
            if path.is_file()
        )
        blob_bytes = b""
        for path in settings.blobs_dir.rglob("*"):
            if path.is_file():
                blob_bytes += path.read_bytes()
    finally:
        approvals._get_embedder = original_approval_embedder
        intelligence._embedder = original_intelligence_embedder
        execution.get_provider = original_provider_getter
        root_logger.removeHandler(handler)

    needles = {
        "raw password": RAW_PASSWORD.encode(),
        "raw aws key": RAW_AWS.encode(),
        "raw email": RAW_EMAIL.encode(),
        "raw private ip": RAW_PRIVATE_IP.encode(),
        "raw card": RAW_CARD.encode(),
        "raw document prose": RAW_PROSE.encode(),
        "raw person name": RAW_PERSON.encode(),
        "raw company word": RAW_COMPANY.encode(),
        "raw hidden phrase": RAW_HIDDEN.encode(),
        "raw unmatched phrase": RAW_UNMATCHED.encode(),
        "raw reveal target": RAW_REVEAL.encode(),
    }
    leaks: list[str] = []
    leaks += _scan_bytes("log output", log_text.encode("utf-8"), needles)
    leaks += _scan_bytes("log files", log_file_bytes, needles)
    leaks += _scan_bytes("SQLite metadata file and WAL", db_bytes, needles)
    leaks += _scan_bytes("encrypted blob directory", blob_bytes, needles)
    leaks += _scan_bytes("audit event payloads", audit_text.encode("utf-8"), needles)
    return ScanResult(ok=not leaks, leaks=leaks)


def main() -> int:
    # Self-test first: a "PASS" must never mean the scanner found nothing.
    self_test_failures = self_test()
    if self_test_failures:
        print("FAIL: scanner self-test did not pass:")
        for failure in self_test_failures:
            print(f"  - {failure}")
        return 1
    print("Self-test passed: the scanner flags a planted value and ignores a clean file.")

    with tempfile.TemporaryDirectory(prefix="aegis-verify-", ignore_cleanup_errors=True) as tmp:
        result = run_flow_and_scan(Path(tmp))
    if result.ok:
        print("PASS: no planted raw value found in logs, SQLite, blobs or audit rows.")
        return 0
    print("FAIL: raw values found outside encrypted storage:")
    for leak in result.leaks:
        print(f"  - {leak}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
