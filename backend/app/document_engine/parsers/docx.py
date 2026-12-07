"""Safe DOCX parsing with bounded OOXML archive inspection."""

from __future__ import annotations

import zipfile
from io import BytesIO

from docx import Document as WordDocument
from docx.opc.exceptions import PackageNotFoundError
from docx.oxml.table import CT_Tbl
from docx.oxml.text.paragraph import CT_P
from docx.table import Table
from docx.text.paragraph import Paragraph

from app.document_engine.parsers.base import DocumentParseError, ExtractedBlock, ExtractedText

_MAX_ARCHIVE_ENTRIES = 10_000
_MAX_UNCOMPRESSED_BYTES = 100 * 1024 * 1024
_MAX_SINGLE_ENTRY_BYTES = 32 * 1024 * 1024
_MAX_COMPRESSION_RATIO = 200


def _heading_level(paragraph: Paragraph) -> int:
    """Return 1-6 if the paragraph uses a heading style, else 0."""
    try:
        style_name = (paragraph.style.name or "").lower()
    except (AttributeError, ValueError):
        return 0
    if not style_name.startswith("heading"):
        return 0
    tail = style_name.split("heading", 1)[1].strip()
    if tail.isdigit():
        level = int(tail)
        return level if 1 <= level <= 6 else 0
    return 0


class DocxParser:
    """Extract paragraph and table text from DOCX without executing content."""

    media_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

    def parse(self, content: bytes) -> ExtractedText:
        _validate_archive(content)
        try:
            document = WordDocument(BytesIO(content))
        except (PackageNotFoundError, zipfile.BadZipFile, KeyError, ValueError) as exc:
            raise DocumentParseError("invalid_docx") from exc
        except Exception as exc:
            # Normalize library internals; do not expose parser details/content.
            raise DocumentParseError("invalid_docx") from exc

        blocks: list[str] = []
        provenance: list[dict[str, int | str]] = []
        extracted_blocks: list[ExtractedBlock] = []
        offset = 0

        def add_block(
            text: str, *, source: str, index: int, heading_level: int = 0
        ) -> None:
            nonlocal offset
            if not text.strip():
                return
            if blocks:
                offset += 1  # newline separator inserted below
            start = offset
            blocks.append(text)
            provenance.append(
                {
                    "source": source,
                    "source_index": index,
                    "char_start": start,
                    "char_end": start + len(text),
                }
            )
            extracted_blocks.append(
                ExtractedBlock(
                    text=text,
                    char_start=start,
                    char_end=start + len(text),
                    heading_level=heading_level,
                    kind="heading" if heading_level else "paragraph",
                )
            )
            offset += len(text)

        paragraph_index = 0
        table_index = 0
        for block in document.element.body.iterchildren():
            if isinstance(block, CT_P):
                paragraph = Paragraph(block, document)
                paragraph_index += 1
                add_block(
                    paragraph.text,
                    source="paragraph",
                    index=paragraph_index,
                    heading_level=_heading_level(paragraph),
                )
            elif isinstance(block, CT_Tbl):
                table = Table(block, document)
                table_index += 1
                for row_index, row in enumerate(table.rows, start=1):
                    row_text = "\t".join(cell.text for cell in row.cells)
                    add_block(
                        row_text,
                        source=f"table:{table_index}:row",
                        index=row_index,
                    )

        return ExtractedText(
            text="\n".join(blocks),
            page_count=None,
            provenance=provenance,
            blocks=extracted_blocks,
        )


def _validate_archive(content: bytes) -> None:
    """Reject malformed or resource-amplifying ZIP containers before parsing."""
    try:
        with zipfile.ZipFile(BytesIO(content)) as archive:
            entries = archive.infolist()
            if len(entries) > _MAX_ARCHIVE_ENTRIES:
                raise DocumentParseError("docx_too_many_entries")
            total_uncompressed = 0
            for entry in entries:
                if entry.flag_bits & 0x1:
                    raise DocumentParseError("docx_encrypted_entry")
                if entry.file_size > _MAX_SINGLE_ENTRY_BYTES:
                    raise DocumentParseError("docx_entry_too_large")
                total_uncompressed += entry.file_size
                if total_uncompressed > _MAX_UNCOMPRESSED_BYTES:
                    raise DocumentParseError("docx_expansion_too_large")
                if entry.file_size and entry.compress_size == 0:
                    raise DocumentParseError("docx_invalid_compression")
                if (
                    entry.compress_size
                    and entry.file_size / entry.compress_size > _MAX_COMPRESSION_RATIO
                ):
                    raise DocumentParseError("docx_compression_ratio_too_high")
            names = {entry.filename for entry in entries}
            if "[Content_Types].xml" not in names or "word/document.xml" not in names:
                raise DocumentParseError("invalid_docx")
    except DocumentParseError:
        raise
    except (zipfile.BadZipFile, OSError, ValueError) as exc:
        raise DocumentParseError("invalid_docx") from exc
