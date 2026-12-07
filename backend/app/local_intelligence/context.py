"""Local context assembly over retrieved chunks (no external calls)."""

from __future__ import annotations

from dataclasses import dataclass

from app.local_intelligence.contracts import EmbeddingProvider, SearchHit


@dataclass(frozen=True)
class ContextPackage:
    text: str
    estimated_tokens: int
    source_refs: tuple[dict[str, int | str], ...]
    included_chunk_ids: tuple[str, ...]
    excluded_chunk_ids: tuple[str, ...]


def assemble_context(
    hits: list[SearchHit],
    *,
    embedder: EmbeddingProvider,
    max_tokens: int,
    include_source_labels: bool = True,
) -> ContextPackage:
    """Select ranked hits under a real model-token budget, preserving source refs.

    The limit counts passage text using the local model tokenizer. Labels and
    separator markup are intentionally excluded from this count; callers should
    reserve additional prompt tokens when they add their own framing.

    When ``include_source_labels`` is false, outbound text uses opaque ``[Source N]``
    markers (no filenames, page numbers or chunk IDs) and the rich metadata is
    returned only in ``source_refs`` for local display.
    """
    if max_tokens < 1:
        raise ValueError("invalid_context_token_limit")
    selected: list[SearchHit] = []
    selected_texts: list[str] = []
    excluded: list[str] = []
    current_tokens = 0

    # Search already returns relevance order. Exact duplicate chunk content is
    # discarded to avoid spending the context budget redundantly.
    seen_text: set[str] = set()
    for hit in hits:
        normalized = hit.text.strip()
        if not normalized or normalized in seen_text:
            if hit.chunk_id:
                excluded.append(hit.chunk_id)
            continue
        count = embedder.count_tokens(normalized)
        if count <= 0 or count > max_tokens - current_tokens:
            excluded.append(hit.chunk_id)
            continue
        selected.append(hit)
        selected_texts.append(normalized)
        seen_text.add(normalized)
        current_tokens += count

    rendered = []
    refs: list[dict[str, int | str]] = []
    for index, (hit, text) in enumerate(zip(selected, selected_texts, strict=True), start=1):
        if include_source_labels:
            source = f"{hit.original_filename} ({hit.chunk_id})"
            if hit.page_start is not None:
                page_range = (
                    str(hit.page_start)
                    if hit.page_start == hit.page_end
                    else f"{hit.page_start}-{hit.page_end}"
                )
                source += f" — page {page_range}"
            if hit.heading_path:
                source += " — " + " > ".join(hit.heading_path)
            rendered.append(f"[Source: {source}]\n{text}")
        else:
            rendered.append(f"[Source {index}]\n{text}")
        refs.append(
            {
                "workspace_id": hit.workspace_id,
                "document_id": hit.document_id,
                "chunk_id": hit.chunk_id,
                "char_start": hit.char_start,
                "char_end": hit.char_end,
                **({"page_start": hit.page_start} if hit.page_start is not None else {}),
                **({"page_end": hit.page_end} if hit.page_end is not None else {}),
                "filename": hit.original_filename,
            }
        )

    return ContextPackage(
        text="\n\n".join(rendered),
        estimated_tokens=current_tokens,
        source_refs=tuple(refs),
        included_chunk_ids=tuple(hit.chunk_id for hit in selected),
        excluded_chunk_ids=tuple(excluded),
    )
