"""Result broker: stores responses encrypted, scoped per workspace, never raw in SQLite."""

from __future__ import annotations

import json
import logging
import re
import uuid
from datetime import UTC, datetime

from app.encrypted_storage.blob_store import BlobStoreFactory
from app.provider_gateway.response_validation import ValidationResult

logger = logging.getLogger(__name__)

BROKER_FORMAT_VERSION = 1
_PAYLOAD_TOKEN_RE = re.compile(r"\[\[AEGIS:TOKEN:[0-9a-f]{32}\]\]")


def result_blob_id(result_id: str) -> str:
    return f"broker:{result_id}:v1"


def store_result(
    *,
    blobs: BlobStoreFactory,
    workspace_id: str,
    task: str,
    agent: str,
    provider: str,
    model: str,
    payload_hash: str,
    text: str,
    validation: ValidationResult,
    source_refs: list[dict[str, int | str]] | None = None,
    payload_tokens: list[str] | None = None,
) -> str:
    """Persist an external response encrypted. Returns the result id."""
    result_id = str(uuid.uuid4())
    payload = json.dumps(
        {
            "format_version": BROKER_FORMAT_VERSION,
            "result_id": result_id,
            "workspace_id": workspace_id,
            "task": task,
            "agent": agent,
            "provider": provider,
            "model": model,
            "payload_hash": payload_hash,
            "received_at": datetime.now(UTC).isoformat(),
            "status": validation.status,
            "leak_categories": list(validation.leak_categories),
            "injection_signals": list(validation.injection_signals),
            "notes": list(validation.notes),
            "source_refs": source_refs or [],
            "payload_tokens": sorted(set(payload_tokens or [])),
            "text": text,
        },
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode("utf-8")
    blobs.for_workspace(workspace_id).put(result_blob_id(result_id), payload)
    logger.info(
        "broker stored result workspace=%s id=%s status=%s",
        workspace_id,
        result_id,
        validation.status,
    )
    return result_id


def read_result(
    *, blobs: BlobStoreFactory, workspace_id: str, result_id: str
) -> dict[str, object]:
    payload = blobs.for_workspace(workspace_id).get(result_blob_id(result_id))
    decoded = json.loads(payload)
    if not isinstance(decoded, dict) or decoded.get("format_version") != BROKER_FORMAT_VERSION:
        raise ValueError("result_unsupported")
    return decoded
