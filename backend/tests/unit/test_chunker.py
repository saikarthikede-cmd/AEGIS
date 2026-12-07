"""Unit tests for structure-aware chunking."""

from __future__ import annotations

from app.document_engine.chunker import chunk_document, estimate_tokens
from app.document_engine.parsers.base import ExtractedBlock, ExtractedText


def _extracted(blocks: list[ExtractedBlock]) -> ExtractedText:
    text_parts: list[str] = []
    normalized: list[ExtractedBlock] = []
    offset = 0
    for block in blocks:
        if text_parts:
            text_parts.append("\n")
            offset += 1
        start = offset
        text_parts.append(block.text)
        offset += len(block.text)
        normalized.append(
            ExtractedBlock(
                text=block.text,
                char_start=start,
                char_end=offset,
                page=block.page,
                heading_level=block.heading_level,
                kind=block.kind,
            )
        )
    return ExtractedText(
        text="".join(text_parts), page_count=None, provenance=[], blocks=normalized
    )


def _block(text: str, start: int, heading: int = 0, page: int | None = None) -> ExtractedBlock:
    return ExtractedBlock(
        text=text,
        char_start=start,
        char_end=start + len(text),
        page=page,
        heading_level=heading,
    )


def test_empty_document_produces_no_chunks() -> None:
    assert chunk_document("d1", _extracted([])) == []


def test_stable_ids_and_contiguous_spans() -> None:
    blocks = [_block(f"Paragraph number {i}", start=i * 20) for i in range(3)]
    chunks = chunk_document("doc-1", _extracted(blocks))
    assert [c.chunk_id for c in chunks] == [
        f"chunk:doc-1:{i}" for i in range(len(chunks))
    ]
    assert [c.ordinal for c in chunks] == list(range(len(chunks)))
    for chunk in chunks:
        # Every chunk maps back to a real slice of the source text.
        assert chunk.text == _extracted(blocks).text[chunk.char_start : chunk.char_end]


def test_headings_start_new_chunks_and_set_path() -> None:
    blocks = [
        _block("Overview", start=0, heading=1),
        _block("Body under overview", start=9),
        _block("Details", start=28, heading=2),
        _block("Body under details", start=36),
    ]
    chunks = chunk_document("d", _extracted(blocks), target_chars=1000)
    assert chunks[0].heading_path == ("Overview",)
    assert chunks[1].heading_path == ("Overview", "Details")


def test_markdown_heading_markers_are_stripped_from_breadcrumbs() -> None:
    from app.document_engine.parsers.base import TextParser

    extracted = TextParser().parse(b"# Title\nbody text\n## Sub\nmore text")
    chunks = chunk_document("d", extracted, target_chars=1000)
    # The heading text in chunk body keeps its source form, but the breadcrumb is clean.
    assert "# Title" in chunks[0].text
    assert chunks[0].heading_path[0] == "Title"
    flat = [h for c in chunks for h in c.heading_path]
    assert all(not h.startswith("#") for h in flat)


def test_target_size_splits_content() -> None:
    blocks = [_block("x" * 200, start=i * 200) for i in range(5)]
    chunks = chunk_document("d", _extracted(blocks), target_chars=500, overlap_chars=0)
    assert len(chunks) >= 2
    # No chunk should grossly exceed the target when blocks are small.
    assert all(len(c.text) <= 900 for c in chunks)


def test_overlap_repeats_context_between_chunks() -> None:
    blocks = [_block(char * 100, start=0) for char in "abc"]
    extracted = _extracted(blocks)
    chunks = chunk_document("d", extracted, target_chars=220, overlap_chars=80)
    assert len(chunks) == 2
    # Whole-block overlap is exact and is applied only when it fits the target.
    assert chunks[0].text[-20:] in chunks[1].text
    assert all(
        chunk.text == extracted.text[chunk.char_start : chunk.char_end]
        for chunk in chunks
    )


def test_oversized_block_is_split_and_never_empty() -> None:
    giant = _block("Sentence. " * 500, start=0)  # ~5000 chars
    chunks = chunk_document("d", _extracted([giant]), target_chars=1000, max_chars=2000)
    assert chunks
    assert all(c.text.strip() for c in chunks)
    assert all(len(c.text) <= 2000 for c in chunks)


def test_page_provenance_is_carried_through() -> None:
    blocks = [
        _block("page one text", start=0, page=1),
        _block("page two text", start=13, page=2),
    ]
    chunks = chunk_document("d", _extracted(blocks), target_chars=1000)
    assert chunks[0].page_start == 1
    assert chunks[0].page_end == 2


def test_invalid_config_is_rejected() -> None:
    blocks = [_block("hello", start=0)]
    import pytest

    with pytest.raises(ValueError):
        chunk_document("d", _extracted(blocks), target_chars=100, overlap_chars=100)
    with pytest.raises(ValueError):
        chunk_document("d", _extracted(blocks), target_chars=0)


def test_token_estimate_is_never_zero_for_nonempty() -> None:
    assert estimate_tokens("") == 0
    assert estimate_tokens("a") == 1
    assert estimate_tokens("a" * 100) == 25
