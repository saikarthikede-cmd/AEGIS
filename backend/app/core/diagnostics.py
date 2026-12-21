"""Local, redacted diagnostics snapshot.

The bundle is produced and consumed **entirely on the local machine** — there is
no upload path and no telemetry (owner decision 2026-12-08: local-only
diagnostics). It contains environment/version facts, health, metadata-only
counts, and audit-chain status. It never includes document content, secrets,
tokens or file names, and the JSON service layer runs every string through the
same redactor the logger uses.

Use it to attach evidence to a bug report without shipping confidential data:

    aegis-diagnostics --out diagnostics.json
"""

from __future__ import annotations

import argparse
import json
import logging
import platform
import sys
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import func, select

from app.audit_engine.models import AuditEvent
from app.audit_engine.service import verify_chain
from app.config import Settings
from app.core.database import Database
from app.core.logging import redact

logger = logging.getLogger(__name__)

BUNDLE_FORMAT_VERSION = 1


def _count(session, model) -> int:  # type: ignore[no-untyped-def]
    return int(session.execute(select(func.count()).select_from(model)).scalar_one())


def _collect_environment(settings: Settings, session) -> dict[str, object]:  # type: ignore[no-untyped-def]
    from app.core.app_settings import effective_egress_enabled
    from app.version import build_commit

    return {
        "app": settings.app_name,
        "version": settings.version,
        "commit": build_commit(),
        "environment": settings.environment,
        "operating_mode": settings.operating_mode,
        "python": platform.python_version(),
        "platform": platform.system(),
        "platform_release": platform.release(),
        "frozen": bool(getattr(sys, "frozen", False)),
        # Egress posture is important context and safe to report.
        "external_egress_enabled": effective_egress_enabled(settings, session),
        "egress_user_controlled": settings.egress_user_controlled,
        "dev_mode": settings.dev_mode,
    }


def _collect_storage(settings: Settings) -> dict[str, object]:
    db_path = settings.database_path
    blob_root = settings.blobs_dir
    blob_count = sum(1 for _ in blob_root.rglob("*.bin")) if blob_root.exists() else 0
    return {
        "data_dir_present": settings.data_dir.exists(),
        "database_bytes": db_path.stat().st_size if db_path.is_file() else 0,
        "blob_files": blob_count,
        "master_key_present": (settings.secrets_dir / "master.key.dpapi").is_file(),
    }


def collect_diagnostics(settings: Settings, session) -> dict[str, object]:  # type: ignore[no-untyped-def]
    """Build the redacted snapshot dict. ``session`` is an app-managed Session."""
    from app.document_engine.models import Document
    from app.provider_gateway.approval_models import Approval
    from app.workspace.models import Workspace

    ok, first_bad_seq = verify_chain(session)
    counts = {
        "workspaces_active": int(
            session.execute(
                select(func.count())
                .select_from(Workspace)
                .where(Workspace.deleted_at.is_(None))
            ).scalar_one()
        ),
        "documents_all": _count(session, Document),
        "approvals_all": _count(session, Approval),
        "audit_events": _count(session, AuditEvent),
    }
    bundle = {
        "bundle_format_version": BUNDLE_FORMAT_VERSION,
        "generated_at": datetime.now(UTC).isoformat(),
        "environment": _collect_environment(settings, session),
        "storage": _collect_storage(settings),
        "counts": counts,
        "audit_chain": {"ok": ok, "first_bad_seq": first_bad_seq},
        "telemetry": "none (local-only diagnostics; nothing is transmitted)",
    }
    # Defence in depth: redact the serialized bundle even though each field is
    # already non-sensitive, in case a future field carries a value that looks
    # like a credential.
    serialized = json.dumps(bundle, sort_keys=True, default=str)
    return json.loads(redact(serialized))


def write_bundle(settings: Settings, destination: Path) -> Path:
    """Write the diagnostics bundle to ``destination`` (local file)."""
    database = Database(settings.database_path)
    try:
        settings.ensure_directories()
        session = database.session_factory()
        try:
            bundle = collect_diagnostics(settings, session)
        finally:
            session.close()
    finally:
        database.dispose()
    destination = destination.expanduser().resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(bundle, indent=2, sort_keys=True), encoding="utf-8")
    return destination


def main() -> int:
    parser = argparse.ArgumentParser(description="Write a local, redacted AEGIS diagnostics bundle")
    parser.add_argument("--out", type=Path, default=Path("aegis-diagnostics.json"))
    args = parser.parse_args()
    settings = Settings()
    path = write_bundle(settings, args.out)
    print(f"Diagnostics written to {path} (local only; review before sharing)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
