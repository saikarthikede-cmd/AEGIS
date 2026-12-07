"""Unit tests for TXT and DOCX parsers with provenance."""

from __future__ import annotations

import io
import zipfile

import pytest
from docx import Document as WordDocument

from app.document_engine.parsers.base import DocumentParseError, TextParser
from app.document_engine.parsers.docx import DocxParser


def _make_docx() -> bytes:
    document = WordDocument()
    document.add_paragraph("Architecture overview")
    document.add_paragraph("Second paragraph")
    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Service A"
    table.cell(0, 1).text = "Service B"
    output = io.BytesIO()
    document.save(output)
    return output.getvalue()


def test_docx_extracts_paragraphs_and_tables_with_offsets() -> None:
    parsed = DocxParser().parse(_make_docx())

    assert parsed.text == "Architecture overview\nSecond paragraph\nService A\tService B"
    assert parsed.page_count is None
    assert parsed.provenance[0] == {
        "source": "paragraph",
        "source_index": 1,
        "char_start": 0,
        "char_end": len("Architecture overview"),
    }
    assert parsed.provenance[-1]["source"] == "table:1:row"
    assert parsed.provenance[-1]["char_start"] == len("Architecture overview\nSecond paragraph\n")


def test_docx_rejects_arbitrary_zip() -> None:
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        archive.writestr("payload.txt", "not docx")
    with pytest.raises(DocumentParseError) as exc:
        DocxParser().parse(output.getvalue())
    assert exc.value.code == "invalid_docx"


def test_docx_rejects_corrupt_zip() -> None:
    with pytest.raises(DocumentParseError):
        DocxParser().parse(b"PK\x03\x04corrupt")


def test_text_parser_preserves_text_and_line_provenance() -> None:
    result = TextParser().parse(b"first line\r\n\r\nthird line\r\n")

    assert result.text == "first line\n\nthird line\n"
    assert result.page_count is None
    assert result.provenance == [
        {"line_start": 1, "line_end": 1, "char_start": 0, "char_end": 10},
        {"line_start": 3, "line_end": 3, "char_start": 12, "char_end": 22},
    ]


def test_text_parser_accepts_utf8_bom() -> None:
    result = TextParser().parse(b"\xef\xbb\xbfhello")
    assert result.text == "hello"
    assert result.provenance[0]["char_start"] == 0


def test_text_parser_normalizes_old_mac_line_endings() -> None:
    result = TextParser().parse(b"one\rtwo")
    assert result.text == "one\ntwo"
    assert [item["line_start"] for item in result.provenance] == [1, 2]


def test_text_parser_rejects_invalid_utf8() -> None:
    with pytest.raises(DocumentParseError) as exc:
        TextParser().parse(b"bad\xfftext")
    assert exc.value.code == "invalid_text_encoding"
