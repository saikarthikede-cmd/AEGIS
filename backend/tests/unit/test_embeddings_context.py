"""Unit tests for local context assembly and model cache enforcement."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.local_intelligence.context import assemble_context
from app.local_intelligence.contracts import SearchHit
from app.local_intelligence.embeddings import FastEmbedProvider
from app.local_intelligence.model_provisioning import (
    MANIFEST_NAME,
    MANIFEST_VERSION,
    MODEL_FILES,
    MODEL_NAME,
    MODEL_REPOSITORY,
    MODEL_REVISION,
    verify_model_snapshot,
)


class FakeEmbedder:
    model_name = "test-model"
    dimension = 2

    def count_tokens(self, text: str) -> int:
        return max(1, (len(text) + 3) // 4)


def _hit(chunk_id: str, text: str, score: float = 0.9) -> SearchHit:
    return SearchHit(
        workspace_id="ws",
        document_id="doc",
        chunk_id=chunk_id,
        score=score,
        text=text,
        char_start=0,
        char_end=len(text),
        page_start=2,
        page_end=2,
        heading_path=("Architecture",),
        original_filename="system.docx",
    )


def test_context_obeys_token_limit_and_preserves_source_references() -> None:
    hits = [_hit("c1", "first useful passage"), _hit("c2", "second passage")]
    package = assemble_context(hits, embedder=FakeEmbedder(), max_tokens=5)
    assert package.estimated_tokens <= 5
    assert package.included_chunk_ids
    assert package.source_refs[0]["chunk_id"] == package.included_chunk_ids[0]
    assert "page 2" in package.text
    assert "Architecture" in package.text


def test_context_deduplicates_exact_passage_text() -> None:
    package = assemble_context(
        [_hit("c1", "same passage"), _hit("c2", "same passage")],
        embedder=FakeEmbedder(),
        max_tokens=100,
    )
    assert package.included_chunk_ids == ("c1",)
    assert package.excluded_chunk_ids == ("c2",)


def test_context_rejects_bad_token_limit() -> None:
    with pytest.raises(ValueError, match="invalid_context_token_limit"):
        assemble_context([], embedder=FakeEmbedder(), max_tokens=0)


def test_model_snapshot_manifest_checks_files_and_identity(tmp_path: Path) -> None:
    import hashlib
    import json

    records = {}
    for name in MODEL_FILES:
        (tmp_path / name).write_bytes(f"fixture:{name}".encode())
        data = (tmp_path / name).read_bytes()
        records[name] = {"size": len(data), "sha256": hashlib.sha256(data).hexdigest()}
    (tmp_path / MANIFEST_NAME).write_text(
        json.dumps(
            {
                "format_version": MANIFEST_VERSION,
                "model_name": MODEL_NAME,
                "repository": MODEL_REPOSITORY,
                "revision": MODEL_REVISION,
                "files": records,
            }
        ),
        encoding="utf-8",
    )
    verify_model_snapshot(tmp_path)

    (tmp_path / "model_optimized.onnx").write_bytes(b"tampered")
    with pytest.raises(ValueError, match="embedding_model_file_integrity_failed"):
        verify_model_snapshot(tmp_path)


def test_fastembed_provider_requires_preprovisioned_model(tmp_path: Path) -> None:
    # A missing local cache must fail without trying to reach the network.
    from app.local_intelligence.contracts import ModelUnavailableError

    with pytest.raises(ModelUnavailableError):
        FastEmbedProvider(tmp_path / "missing")


def test_get_cached_embedder_builds_once_and_reuses(tmp_path: Path, monkeypatch) -> None:
    import hashlib
    import json

    from app.local_intelligence import embeddings

    records = {}
    for name in MODEL_FILES:
        (tmp_path / name).write_bytes(f"fixture:{name}".encode())
        data = (tmp_path / name).read_bytes()
        records[name] = {"size": len(data), "sha256": hashlib.sha256(data).hexdigest()}
    (tmp_path / MANIFEST_NAME).write_text(
        json.dumps(
            {
                "format_version": MANIFEST_VERSION,
                "model_name": MODEL_NAME,
                "repository": MODEL_REPOSITORY,
                "revision": MODEL_REVISION,
                "files": records,
            }
        ),
        encoding="utf-8",
    )

    builds = {"count": 0}

    class FakeTextEmbedding:
        @staticmethod
        def get_embedding_size(_model: str) -> int:
            return 384

        def __init__(self, **_kwargs) -> None:
            builds["count"] += 1

    monkeypatch.setattr(embeddings, "TextEmbedding", FakeTextEmbedding)
    monkeypatch.setattr(embeddings, "_EMBEDDER_CACHE", {})

    first = embeddings.get_cached_embedder(tmp_path)
    second = embeddings.get_cached_embedder(tmp_path)
    assert first is second
    assert builds["count"] == 1
