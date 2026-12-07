"""Structure-aware chunking.

Turns :class:`ExtractedBlock` units into stable, provenance-tagged chunks. The
chunker:

- starts a new chunk at structural boundaries (headings) and when a character
  budget is exceeded,
- keeps table rows and lines whole where possible,
- decomposes an oversized block into sentence (then hard-split) sub-blocks so the
  normal packing loop still applies overlap between chunks,
- applies an overlap between consecutive chunks by re-using whole trailing blocks,
- assigns stable IDs ``chunk:{document_id}:{ordinal}`` and precise source spans.

Guarantee: for every chunk, ``chunk.text == extracted.text[char_start:char_end]``.
Overlap is achieved by re-using whole blocks, so the slice invariant holds even
when chunks overlap.

Token counts are estimated (``CHARS_PER_TOKEN``); AEGIS does not use a tokenizer
to keep this deterministic and dependency-free. The estimate is conservative so
the context engine can enforce limits safely.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.document_engine.parsers.base import ExtractedBlock, ExtractedText

CHARS_PER_TOKEN = 4
DEFAULT_TARGET_CHARS = 1200
DEFAULT_OVERLAP_CHARS = 150
DEFAULT_MAX_CHARS = 4000

_SENTENCE_END = re.compile(r"[.!?](?:[ \t]+|\n+|$)")


@dataclass(frozen=True)
class Chunk:
    """A stable, provenance-tagged slice of a document."""

    chunk_id: str
    ordinal: int
    text: str
    char_start: int
    char_end: int
    page_start: int | None
    page_end: int | None
    heading_path: tuple[str, ...]
    kind: str
    token_estimate: int

    def to_dict(self) -> dict[str, object]:
        return {
            "chunk_id": self.chunk_id,
            "ordinal": self.ordinal,
            "char_start": self.char_start,
            "char_end": self.char_end,
            "page_start": self.page_start,
            "page_end": self.page_end,
            "heading_path": list(self.heading_path),
            "kind": self.kind,
            "token_estimate": self.token_estimate,
        }


@dataclass
class _Section:
    """Accumulated blocks under the same heading path."""

    heading_path: tuple[str, ...] = ()
    blocks: list[ExtractedBlock] = field(default_factory=list)


def estimate_tokens(text: str) -> int:
    """Conservative token estimate; never under-counts by rounding down to 0."""
    if not text:
        return 0
    return max(1, (len(text) + CHARS_PER_TOKEN - 1) // CHARS_PER_TOKEN)


def chunk_document(
    document_id: str,
    extracted: ExtractedText,
    *,
    target_chars: int = DEFAULT_TARGET_CHARS,
    overlap_chars: int = DEFAULT_OVERLAP_CHARS,
    max_chars: int = DEFAULT_MAX_CHARS,
) -> list[Chunk]:
    """Chunk extracted content into stable, structure-aware slices."""
    if target_chars <= 0 or max_chars < target_chars:
        raise ValueError("invalid_chunk_config")
    if overlap_chars < 0 or overlap_chars >= target_chars:
        raise ValueError("invalid_chunk_config")

    text = extracted.text
    if not extracted.blocks:
        return []

    chunks: list[Chunk] = []
    ordinal = 0
    for section in _group_sections(extracted.blocks):
        expanded = _expand_blocks(section.blocks, target_chars, max_chars)
        for piece in _pack(expanded, target_chars, overlap_chars):
            first, last = piece[0], piece[-1]
            start, end = first.char_start, last.char_end
            body = text[start:end]
            if not body.strip():
                continue
            page_values = [b.page for b in piece if b.page is not None]
            chunks.append(
                Chunk(
                    chunk_id=f"chunk:{document_id}:{ordinal}",
                    ordinal=ordinal,
                    text=body,
                    char_start=start,
                    char_end=end,
                    page_start=min(page_values) if page_values else None,
                    page_end=max(page_values) if page_values else None,
                    heading_path=section.heading_path,
                    kind="heading" if first.heading_level else "content",
                    token_estimate=estimate_tokens(body),
                )
            )
            ordinal += 1
    return chunks


def _group_sections(blocks: list[ExtractedBlock]) -> list[_Section]:
    """Group blocks into sections, starting a new section at each heading."""
    sections: list[_Section] = []
    current = _Section()
    heading_stack: list[tuple[int, str]] = []

    for block in blocks:
        if block.heading_level:
            if current.blocks:
                sections.append(current)
            while heading_stack and heading_stack[-1][0] >= block.heading_level:
                heading_stack.pop()
            heading_stack.append((block.heading_level, _clean_heading(block.text)))
            current = _Section(heading_path=tuple(h[1] for h in heading_stack))
            current.blocks.append(block)
        else:
            current.blocks.append(block)

    if current.blocks:
        sections.append(current)
    return sections


def _clean_heading(text: str) -> str:
    """Strip Markdown ATX markers from a heading for use in breadcrumbs."""
    return text.strip().lstrip("#").strip()


def _expand_blocks(
    blocks: list[ExtractedBlock], target_chars: int, max_chars: int
) -> list[ExtractedBlock]:
    """Split any block larger than ``max_chars`` into sentence/hard sub-blocks."""
    expanded: list[ExtractedBlock] = []
    for block in blocks:
        if len(block.text) <= max_chars:
            expanded.append(block)
        else:
            expanded.extend(_split_oversized(block, target_chars, max_chars))
    return expanded


def _pack(
    blocks: list[ExtractedBlock], target_chars: int, overlap_chars: int
) -> list[list[ExtractedBlock]]:
    """Pack blocks using source-span sizes and bounded whole-block overlap."""
    pieces: list[list[ExtractedBlock]] = []
    current: list[ExtractedBlock] = []

    for block in blocks:
        if current and block.char_end - current[0].char_start > target_chars:
            pieces.append(current)
            current = _overlap_tail(
                current,
                overlap_chars,
                next_block=block,
                target_chars=target_chars,
            )
        current.append(block)

    if current:
        pieces.append(current)
    return pieces


def _overlap_tail(
    blocks: list[ExtractedBlock],
    overlap_chars: int,
    *,
    next_block: ExtractedBlock,
    target_chars: int,
) -> list[ExtractedBlock]:
    """Pick the largest trailing whole-block overlap that still fits next block."""
    if overlap_chars <= 0:
        return []
    tail: list[ExtractedBlock] = []
    for block in reversed(blocks):
        candidate = [block, *tail]
        if next_block.char_end - candidate[0].char_start > target_chars:
            break
        tail = candidate
        if tail[-1].char_end - tail[0].char_start >= overlap_chars:
            # Keep gathering while it fits target; this gets overlap close to
            # target instead of dropping all overlap when a whole block is large.
            continue
    return tail


def _split_oversized(
    block: ExtractedBlock, target_chars: int, max_chars: int
) -> list[ExtractedBlock]:
    """Split one block into sentence-sized sub-blocks, hard-splitting if needed."""
    pieces: list[str] = []
    buffer = ""
    for sentence in _split_sentences(block.text):
        if buffer and len(buffer) + len(sentence) > target_chars:
            pieces.append(buffer)
            buffer = sentence
        else:
            buffer += sentence
    if buffer:
        pieces.append(buffer)

    result: list[ExtractedBlock] = []
    cursor = block.char_start
    for piece_text in pieces:
        for hard in _hard_split(piece_text, max_chars):
            result.append(
                ExtractedBlock(
                    text=hard,
                    char_start=cursor,
                    char_end=cursor + len(hard),
                    page=block.page,
                    heading_level=block.heading_level,
                    kind=block.kind,
                )
            )
            cursor += len(hard)
    return result


def _split_sentences(text: str) -> list[str]:
    """Split at sentence boundaries while retaining every separator character."""
    result: list[str] = []
    start = 0
    for match in _SENTENCE_END.finditer(text):
        end = match.end()
        if end > start:
            result.append(text[start:end])
            start = end
    if start < len(text):
        result.append(text[start:])
    return result or ([text] if text else [])


def _hard_split(text: str, max_chars: int) -> list[str]:
    if len(text) <= max_chars:
        return [text]
    return [text[i : i + max_chars] for i in range(0, len(text), max_chars)]
