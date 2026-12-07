"""Local PDF text extraction with page-level provenance."""

from __future__ import annotations

from io import BytesIO

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from app.document_engine.parsers.base import DocumentParseError, ExtractedBlock, ExtractedText

_MAX_PAGES = 10_000


class PdfParser:
    """Extract text page-by-page, preserving page and character provenance."""

    media_type = "application/pdf"

    def parse(self, content: bytes) -> ExtractedText:
        try:
            reader = PdfReader(BytesIO(content), strict=True)
            if reader.is_encrypted:
                raise DocumentParseError("encrypted_pdf")
            if len(reader.pages) > _MAX_PAGES:
                raise DocumentParseError("pdf_too_many_pages")

            pages: list[str] = []
            provenance: list[dict[str, int | str]] = []
            blocks: list[ExtractedBlock] = []
            offset = 0
            for page_number, page in enumerate(reader.pages, start=1):
                text = page.extract_text() or ""
                if pages:
                    offset += 1  # page separator inserted in combined text
                start = offset
                pages.append(text)
                provenance.append(
                    {
                        "page": page_number,
                        "char_start": start,
                        "char_end": start + len(text),
                    }
                )
                blocks.extend(_page_blocks(text, start, page_number))
                offset += len(text)
            return ExtractedText(
                text="\n".join(pages),
                page_count=len(reader.pages),
                provenance=provenance,
                blocks=blocks,
            )
        except DocumentParseError:
            raise
        except PdfReadError as exc:
            raise DocumentParseError("invalid_pdf") from exc
        except Exception as exc:
            # pypdf can raise several low-level parser exceptions. Do not expose
            # parser internals or document bytes in API errors/logs.
            raise DocumentParseError("invalid_pdf") from exc


def _page_blocks(page_text: str, page_start: int, page_number: int) -> list[ExtractedBlock]:
    """Split a page's text into line blocks with absolute character offsets."""
    blocks: list[ExtractedBlock] = []
    local = 0
    for line in page_text.split("\n"):
        if line.strip():
            blocks.append(
                ExtractedBlock(
                    text=line,
                    char_start=page_start + local,
                    char_end=page_start + local + len(line),
                    page=page_number,
                    kind="page_paragraph",
                )
            )
        local += len(line) + 1
    return blocks
