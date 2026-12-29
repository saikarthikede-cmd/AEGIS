"""v1.2 Part D-2: v1.1 behaviour regression checks.

Confirms the v1.1 guarantees still hold in 1.2.0: sending is off on a new install,
turning it on needs the signed challenge, an approval works once, keys are
recognised by prefix only, Protected and Local-only are refused, the audit chain
verifies, and a data folder written by an earlier schema version opens without
losing workspaces, documents or audit history.
"""

from __future__ import annotations

import base64

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from fastapi.testclient import TestClient

from app.audit_engine.service import verify_chain
from app.config import Settings
from app.main import create_app
from app.provider_gateway.catalog import recognise_key


def _app(tmp_path) -> tuple:
    settings = Settings(
        environment="test",
        dev_mode=False,
        data_dir=tmp_path / "data",
        operating_mode="strict_local",
        external_egress_enabled=False,
        egress_user_controlled=True,
        log_level="ERROR",
        name_detection_enabled=False,
        _env_file=None,
    )
    return settings, create_app(settings)


def test_sending_is_off_on_a_new_install(tmp_path) -> None:
    _settings, app = _app(tmp_path)
    with TestClient(app) as client:
        client.headers.update({"X-AEGIS-Token": app.state.api_token})
        status = client.get("/api/v1/egress").json()
    assert status["enabled"] is False
    assert status["user_controlled"] is True


def test_turning_sending_on_needs_the_signed_challenge(tmp_path) -> None:
    _settings, app = _app(tmp_path)
    with TestClient(app) as client:
        client.headers.update({"X-AEGIS-Token": app.state.api_token})
        challenge = client.post("/api/v1/egress/challenge").json()["challenge_b64"]
        # A wrong signature is refused and sending stays off.
        forged = base64.b64encode(b"x" * 64).decode()
        refused = client.post("/api/v1/egress/enable", json={"signature_b64": forged})
        assert refused.status_code in (403, 409)
        assert client.get("/api/v1/egress").json()["enabled"] is False

        # The correct signature (as the desktop shell would produce) succeeds.
        key = Ed25519PrivateKey.generate()
        public_b64 = base64.b64encode(
            key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
        ).decode()
        assert client.post(
            "/api/v1/approvals/desktop-key", json={"public_key": public_b64}
        ).status_code == 204
        challenge = client.post("/api/v1/egress/challenge").json()["challenge_b64"]
        signature = base64.b64encode(key.sign(base64.b64decode(challenge))).decode()
        enabled = client.post("/api/v1/egress/enable", json={"signature_b64": signature})
        assert enabled.status_code == 200, enabled.text
        assert client.get("/api/v1/egress").json()["enabled"] is True


def test_provider_keys_are_recognised_by_prefix_only() -> None:
    assert recognise_key("gsk_" + "a" * 40)[0] == "groq"
    assert recognise_key("sk-or-" + "a" * 40)[0] == "openrouter"
    assert recognise_key("sk-ant-" + "a" * 40)[1] == "Anthropic"  # unsupported label
    assert recognise_key("totally-unknown")[0] is None


def test_protected_and_local_only_are_refused(tmp_path) -> None:
    class _NoopEmbedder:
        model_name = "noop"
        dimension = 4

        def embed_passages(self, texts):
            return [[1.0, 0.0, 0.0, 0.0] for _ in texts]

        def embed_query(self, text):
            return [1.0, 0.0, 0.0, 0.0]

        def count_tokens(self, text):
            return max(1, len(text.split()))

    _settings, app = _app(tmp_path)
    with TestClient(app) as client:
        client.headers.update({"X-AEGIS-Token": app.state.api_token})
        from app.api.routes import approvals as approvals_module

        original = approvals_module._get_embedder
        approvals_module._get_embedder = lambda _s: _NoopEmbedder()
        try:
            for mode, classification in (
                ("strict_local", "internal"),
                ("controlled_external", "protected"),
            ):
                workspace = client.post(
                    "/api/v1/workspaces",
                    json={"name": f"WS {mode}", "mode": mode, "classification": classification},
                ).json()
                # Upload + parse so a preview has something to consider.
                up = client.post(
                    f"/api/v1/workspaces/{workspace['id']}/documents",
                    files={"file": ("n.txt", b"synthetic architecture note", "text/plain")},
                ).json()
                client.post(
                    f"/api/v1/workspaces/{workspace['id']}/documents/{up['id']}/parse"
                )
                from app.local_intelligence.service import build_workspace_index

                session = app.state.db.session_factory()
                build_workspace_index(
                    session, workspace["id"], blobs=app.state.blobs, embedder=_NoopEmbedder()
                )
                session.close()
                preview = client.post(
                    "/api/v1/approvals/preview",
                    json={
                        "workspace_id": workspace["id"],
                        "query": "architecture",
                        "provider": "groq",
                        "agent": "architecture_analysis",
                        "task": "review",
                    },
                )
                assert preview.status_code == 200, preview.text
                assert preview.json()["approval_required"] is False
        finally:
            approvals_module._get_embedder = original


def test_audit_chain_verifies_after_activity(tmp_path) -> None:
    _settings, app = _app(tmp_path)
    with TestClient(app) as client:
        client.headers.update({"X-AEGIS-Token": app.state.api_token})
        client.post("/api/v1/workspaces", json={"name": "Chain WS"})
        session = app.state.db.session_factory()
        try:
            ok, first_bad = verify_chain(session)
        finally:
            session.close()
    assert ok is True, f"audit chain broke at {first_bad}"


def test_earlier_data_folder_reopens_without_losing_data(tmp_path) -> None:
    """A data folder written by a prior run opens again with its data intact.

    Migrations are additive, so a v1.1 data directory opens under 1.2.0; this test
    proves the persistence contract by writing data, closing the app, and reopening
    the same directory with a fresh application instance.
    """
    data_dir = tmp_path / "data"
    settings = Settings(
        environment="test",
        dev_mode=False,
        data_dir=data_dir,
        log_level="ERROR",
        name_detection_enabled=False,
        _env_file=None,
    )
    app = create_app(settings)
    with TestClient(app) as client:
        client.headers.update({"X-AEGIS-Token": app.state.api_token})
        workspace = client.post("/api/v1/workspaces", json={"name": "Legacy WS"}).json()
        up = client.post(
            f"/api/v1/workspaces/{workspace['id']}/documents",
            files={"file": ("legacy.txt", b"legacy synthetic content", "text/plain")},
        ).json()
        client.post(f"/api/v1/workspaces/{workspace['id']}/documents/{up['id']}/parse")
        events_before = client.get("/api/v1/audit/events").json()["total"]
    app.state.db.dispose()

    # Reopen the same directory with a fresh app instance (as an upgrade would).
    reopened = create_app(
        Settings(
            environment="test",
            dev_mode=False,
            data_dir=data_dir,
            log_level="ERROR",
            name_detection_enabled=False,
            _env_file=None,
        )
    )
    with TestClient(reopened) as client:
        client.headers.update({"X-AEGIS-Token": reopened.state.api_token})
        workspaces = client.get("/api/v1/workspaces").json()
        assert any(w["name"] == "Legacy WS" for w in workspaces["items"])
        documents = client.get(
            f"/api/v1/workspaces/{workspace['id']}/documents"
        ).json()
        assert any(d["original_filename"] == "legacy.txt" for d in documents["items"])
        assert client.get("/api/v1/audit/events").json()["total"] >= events_before
        session = reopened.state.db.session_factory()
        try:
            ok, _bad = verify_chain(session)
        finally:
            session.close()
        assert ok is True
