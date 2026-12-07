"""Typed parser contracts and safe parser errors.

Parsers return both a normalised ``text`` blob and a list of atomic
:class:`ExtractedBlock` units. Blocks carry source structure (paragraph, table
row, line, page paragraph) and heading levels, which the chunker uses to build
structure-aware chunks without re-parsing.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True)
class ExtractedBlock:
    """An atomic unit of extracted content with source coordinates."""

    text: str
    char_start: int
    char_end: int
    page: int | None = None
    heading_level: int = 0  # 0 = not a heading
    kind: str = "paragraph"  # paragraph | table_row | line | page_paragraph | heading | sentence


@dataclass(frozen=True)
class ExtractedText:
    """Extracted text with coarse provenance and structural blocks."""

    text: str
    page_count: int | None
    provenance: list[dict[str, int | str]]
    blocks: list[ExtractedBlock] = field(default_factory=list)


class DocumentParser(Protocol):
    """Parser contract implemented by each supported format."""

    media_type: str

    def parse(self, content: bytes) -> ExtractedText: ...


class DocumentParseError(Exception):
    """A safe, client-independent parsing failure code."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class TextParser:
    """UTF-8 text (and Markdown) parser preserving line-level provenance.

    Markdown ATX headings (``#`` … ``######``) are recorded as heading blocks so
    the chunker can start sections at heading boundaries.
    """

    media_type = "text/plain"

    def parse(self, content: bytes) -> ExtractedText:
        try:
            text = content.decode("utf-8-sig", errors="strict")
        except UnicodeDecodeError as exc:
            raise DocumentParseError("invalid_text_encoding") from exc

        # Normalize line endings without losing trailing newlines.
        normalized = text.replace("\r\n", "\n").replace("\r", "\n")
        provenance: list[dict[str, int | str]] = []
        blocks: list[ExtractedBlock] = []
        offset = 0
        for line_number, line in enumerate(normalized.split("\n"), start=1):
            if line.strip():
                level = _markdown_heading_level(line)
                provenance.append(
                    {
                        "line_start": line_number,
                        "line_end": line_number,
                        "char_start": offset,
                        "char_end": offset + len(line),
                    }
                )
                blocks.append(
                    ExtractedBlock(
                        text=line,
                        char_start=offset,
                        char_end=offset + len(line),
                        heading_level=level,
                        kind="heading" if level else "line",
                    )
                )
            offset += len(line) + 1
        return ExtractedText(
            text=normalized, page_count=None, provenance=provenance, blocks=blocks
        )


def _markdown_heading_level(line: str) -> int:
    """Return the ATX heading level (1-6) for a Markdown heading line, else 0."""
    stripped = line.lstrip()
    hashes = len(stripped) - len(stripped.lstrip("#"))
    if 1 <= hashes <= 6 and len(stripped) > hashes and stripped[hashes] == " ":
        return hashes
    return 0
