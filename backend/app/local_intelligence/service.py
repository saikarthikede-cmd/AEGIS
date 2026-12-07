"""Encrypted per-workspace index artifacts and semantic retrieval."""

from __future__ import annotations

import json
import logging
import struct
import uuid
from typing import cast

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.document_engine.models import Document
from app.document_engine.service import read_chunks
from app.encrypted_storage.blob_store import BlobStoreFactory
from app.local_intelligence.contracts import (
    EmbeddingProvider,
    IndexIntegrityError,
    SearchHit,
)
from app.local_intelligence.vector_index import FaissVectorIndex

logger = logging.getLogger(__name__)

INDEX_BLOB_ID = "local-intelligence:index:v1"
INDEX_FORMAT_VERSION = 1
SEARCH_MAX_LIMIT = 100


def build_workspace_index(
    session: Session,
    workspace_id: str,
    *,
    blobs: BlobStoreFactory,
    embedder: EmbeddingProvider,
    batch_size: int = 32,
) -> dict[str, int | str]:
    """Build and persist a workspace-only FAISS index and encrypted row metadata."""
    if batch_size < 1 or batch_size > 256:
        raise ValueError("invalid_embedding_batch_size")

    documents = list(
        session.execute(
            select(Document)
            .where(
                Document.workspace_id == workspace_id,
                Document.deleted_at.is_(None),
                Document.status == "parsed",
            )
            .order_by(Document.id.asc())
        )
        .scalars()
        .all()
    )

    passages: list[str] = []
    rows: list[dict[str, int | str]] = []
    for document in documents:
        artifact = read_chunks(session, workspace_id, document.id, blobs=blobs)
        items = artifact.get("chunks")
        if not isinstance(items, list):
            raise IndexIntegrityError("chunk_index_invalid")
        for item in items:
            if not isinstance(item, dict):
                raise IndexIntegrityError("chunk_entry_invalid")
            text = item.get("text")
            chunk_id = item.get("chunk_id")
            ordinal = item.get("ordinal")
            if (
                not isinstance(text, str)
                or not isinstance(chunk_id, str)
                or not isinstance(ordinal, int)
            ):
                raise IndexIntegrityError("chunk_entry_invalid")
            rows.append(
                {
                    "row_id": len(rows),
                    "document_id": document.id,
                    "document_sha256": document.sha256,
                    "document_updated_at": document.updated_at.isoformat(),
                    "chunk_id": chunk_id,
                    "ordinal": ordinal,
                }
            )
            passages.append(text)

    index = FaissVectorIndex(embedder.dimension)
    if passages:
        vectors: list[list[float]] = []
        for start in range(0, len(passages), batch_size):
            batch = embedder.embed_passages(passages[start : start + batch_size])
            if len(batch) != len(passages[start : start + batch_size]):
                raise IndexIntegrityError("embedding_count_mismatch")
            vectors.extend(batch)
        row_ids = [cast(int, row["row_id"]) for row in rows]
        index.add(row_ids, vectors)

    generation = uuid.uuid4().hex
    index_blob = index.serialize()
    meta_blob = json.dumps(
        {
            "format_version": INDEX_FORMAT_VERSION,
            "generation": generation,
            "workspace_id": workspace_id,
            "model_name": embedder.model_name,
            "dimension": embedder.dimension,
            "row_count": len(rows),
            "documents": [
                {
                    "document_id": document.id,
                    "sha256": document.sha256,
                    "updated_at": document.updated_at.isoformat(),
                }
                for document in documents
            ],
            "rows": rows,
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    store = blobs.for_workspace(workspace_id)
    # Frame the two encrypted artifacts together for crash-safe replacement.
    # One authenticated blob is the atomic commit unit; no index/meta generation
    # can be observed partially written.
    artifact = (
        b"AEGIDX1\x00"
        + struct.pack(">Q", len(index_blob))
        + index_blob
        + meta_blob
    )
    store.put(INDEX_BLOB_ID, artifact)

    logger.info(
        "workspace index built workspace=%s chunks=%d model=%s",
        workspace_id,
        len(rows),
        embedder.model_name,
    )
    return {"workspace_id": workspace_id, "chunk_count": len(rows), "generation": generation}


def _unpack_artifact(artifact: bytes) -> tuple[bytes, dict[str, object]]:
    if len(artifact) < 16 or not artifact.startswith(b"AEGIDX1\x00"):
        raise IndexIntegrityError("workspace_index_artifact_invalid")
    index_length = struct.unpack(">Q", artifact[8:16])[0]
    index_end = 16 + index_length
    if index_end >= len(artifact):
        raise IndexIntegrityError("workspace_index_artifact_truncated")
    try:
        metadata = json.loads(artifact[index_end:])
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise IndexIntegrityError("workspace_index_metadata_invalid") from exc
    if not isinstance(metadata, dict):
        raise IndexIntegrityError("workspace_index_metadata_invalid")
    return artifact[16:index_end], metadata


def search_workspace(
    session: Session,
    workspace_id: str,
    query: str,
    *,
    blobs: BlobStoreFactory,
    embedder: EmbeddingProvider,
    limit: int = 10,
) -> list[SearchHit]:
    """Embed query, search one workspace, and resolve hits to encrypted chunks."""
    query = query.strip()
    if not query:
        raise ValueError("query_must_not_be_blank")
    if limit < 1 or limit > SEARCH_MAX_LIMIT:
        raise ValueError("invalid_search_limit")

    store = blobs.for_workspace(workspace_id)
    try:
        raw_index, metadata = _unpack_artifact(store.get(INDEX_BLOB_ID))
    except IndexIntegrityError:
        raise
    except Exception as exc:
        raise IndexIntegrityError("workspace_index_unavailable") from exc
    if metadata.get("format_version") != INDEX_FORMAT_VERSION:
        raise IndexIntegrityError("workspace_index_metadata_invalid")
    if metadata.get("workspace_id") != workspace_id:
        raise IndexIntegrityError("workspace_index_scope_mismatch")
    if (
        metadata.get("model_name") != embedder.model_name
        or metadata.get("dimension") != embedder.dimension
    ):
        raise IndexIntegrityError("workspace_index_model_mismatch")
    rows = metadata.get("rows")
    if not isinstance(rows, list) or metadata.get("row_count") != len(rows):
        raise IndexIntegrityError("workspace_index_rows_invalid")

    index = FaissVectorIndex.deserialize(raw_index, expected_dimension=embedder.dimension)
    if index.count != len(rows):
        raise IndexIntegrityError("workspace_index_count_mismatch")

    documents = list(
        session.execute(
            select(Document)
            .where(
                Document.workspace_id == workspace_id,
                Document.deleted_at.is_(None),
                Document.status == "parsed",
            )
            .order_by(Document.id.asc())
        )
        .scalars()
        .all()
    )
    documents_by_id = {document.id: document for document in documents}
    active_document_ids = set(documents_by_id)
    indexed_document_ids = {
        cast(str, row["document_id"])
        for row in rows
        if isinstance(row, dict) and isinstance(row.get("document_id"), str)
    }
    if active_document_ids != indexed_document_ids:
        raise IndexIntegrityError("workspace_index_stale")
    for row in rows:
        if not isinstance(row, dict) or row.get("document_id") not in documents_by_id:
            raise IndexIntegrityError("workspace_index_row_invalid")
        indexed_document = documents_by_id[cast(str, row["document_id"])]
        if (
            row.get("document_sha256") != indexed_document.sha256
            or row.get("document_updated_at") != indexed_document.updated_at.isoformat()
        ):
            raise IndexIntegrityError("workspace_index_stale")

    vector = embedder.embed_query(query)
    row_hits = index.search(vector, limit)
    if not row_hits:
        return []

    row_map: dict[int, dict[str, int | str]] = {}
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("row_id"), int):
            raise IndexIntegrityError("workspace_index_row_invalid")
        row_map[cast(int, row["row_id"])] = cast(dict[str, int | str], row)

    docs_by_id: dict[str, Document] = {}
    chunks_by_doc: dict[str, dict[str, dict[str, object]]] = {}
    results: list[SearchHit] = []
    for row_id, score in row_hits:
        row = row_map.get(row_id)
        if row is None:
            raise IndexIntegrityError("workspace_index_row_missing")
        document_id = cast(str, row["document_id"])
        document = docs_by_id.get(document_id)
        if document is None:
            document = session.execute(
                select(Document).where(
                    Document.id == document_id,
                    Document.workspace_id == workspace_id,
                    Document.deleted_at.is_(None),
                    Document.status == "parsed",
                )
            ).scalar_one_or_none()
            if document is None:
                # Stale index rows for deleted docs are skipped, not disclosed.
                continue
            docs_by_id[document_id] = document
            artifact = read_chunks(session, workspace_id, document_id, blobs=blobs)
            chunk_items = artifact.get("chunks")
            if not isinstance(chunk_items, list):
                raise IndexIntegrityError("chunk_index_invalid")
            chunks_by_doc[document_id] = {
                cast(str, item["chunk_id"]): cast(dict[str, object], item)
                for item in chunk_items
                if isinstance(item, dict) and isinstance(item.get("chunk_id"), str)
            }
        chunk_id = cast(str, row["chunk_id"])
        chunk = chunks_by_doc[document_id].get(chunk_id)
        if chunk is None:
            raise IndexIntegrityError("workspace_index_chunk_missing")
        results.append(
            SearchHit(
                workspace_id=workspace_id,
                document_id=document_id,
                chunk_id=chunk_id,
                score=score,
                text=cast(str, chunk["text"]),
                char_start=cast(int, chunk["char_start"]),
                char_end=cast(int, chunk["char_end"]),
                page_start=cast(int | None, chunk.get("page_start")),
                page_end=cast(int | None, chunk.get("page_end")),
                heading_path=tuple(cast(list[str], chunk.get("heading_path", []))),
                original_filename=document.original_filename,
            )
        )
    return results
