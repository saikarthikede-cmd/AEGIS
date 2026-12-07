"""Unit tests for DOCX parsing and bounded archive validation."""

from __future__ import annotations

import io
import zipfile

import pytest
from docx import Document as WordDocument

from app.document_engine.parsers.base import DocumentParseError
from app.document_engine.parsers.docx import DocxParser


def _make_docx() -> bytes:
    document = WordDocument()
    document.add_paragraph("Before table")
    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Cell A"
    table.cell(0, 1).text = "Cell B"
    document.add_paragraph("After table")
    output = io.BytesIO()
    document.save(output)
    return output.getvalue()


def test_docx_extracts_paragraphs_and_tables_in_document_order() -> None:
    parsed = DocxParser().parse(_make_docx())

    assert parsed.text == "Before table\nCell A\tCell B\nAfter table"
    assert parsed.page_count is None
    assert [item["source"] for item in parsed.provenance] == [
        "paragraph",
        "table:1:row",
        "paragraph",
    ]
    assert parsed.provenance[0]["char_start"] == 0
    assert parsed.provenance[-1]["char_end"] == len(parsed.text)


def test_docx_rejects_arbitrary_zip() -> None:
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        archive.writestr("payload.txt", "not docx")
    with pytest.raises(DocumentParseError) as exc:
        DocxParser().parse(output.getvalue())
    assert exc.value.code == "invalid_docx"


def test_docx_rejects_corrupt_zip() -> None:
    with pytest.raises(DocumentParseError) as exc:
        DocxParser().parse(b"PK\x03\x04corrupt")
    assert exc.value.code == "invalid_docx"


def test_docx_rejects_high_compression_ratio() -> None:
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("word/document.xml", "A" * (2 * 1024 * 1024))
    with pytest.raises(DocumentParseError) as exc:
        DocxParser().parse(output.getvalue())
    assert exc.value.code == "docx_compression_ratio_too_high"


def test_docx_rejects_missing_required_parts() -> None:
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("word/styles.xml", "<styles/>")
    with pytest.raises(DocumentParseError):
        DocxParser().parse(output.getvalue())


def test_docx_heading_styles_produce_heading_blocks() -> None:
    document = WordDocument()
    document.add_heading("Chapter One", level=1)
    document.add_paragraph("Body text")
    output = io.BytesIO()
    document.save(output)

    parsed = DocxParser().parse(output.getvalue())
    headings = [b for b in parsed.blocks if b.heading_level]
    assert len(headings) == 1
    assert headings[0].heading_level == 1
    assert headings[0].text == "Chapter One"
