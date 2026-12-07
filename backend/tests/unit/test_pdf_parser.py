"""Unit tests for PDF parsing and page provenance."""

from __future__ import annotations

from io import BytesIO

import pytest
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from app.document_engine.parsers.base import DocumentParseError
from app.document_engine.parsers.pdf import PdfParser


def _make_pdf(pages: list[str], *, password: str | None = None) -> bytes:
    writer = PdfWriter()
    for text in pages:
        page = writer.add_blank_page(width=612, height=792)
        font = writer._add_object(
            DictionaryObject(
                {
                    NameObject("/Type"): NameObject("/Font"),
                    NameObject("/Subtype"): NameObject("/Type1"),
                    NameObject("/BaseFont"): NameObject("/Helvetica"),
                }
            )
        )
        page[NameObject("/Resources")] = DictionaryObject(
            {
                NameObject("/Font"): DictionaryObject(
                    {NameObject("/F1"): font}
                )
            }
        )
        stream = DecodedStreamObject()
        escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        stream.set_data(f"BT /F1 12 Tf 72 720 Td ({escaped}) Tj ET".encode())
        page[NameObject("/Contents")] = writer._add_object(stream)
    if password:
        writer.encrypt(password)
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


def test_pdf_parser_extracts_pages_with_offsets() -> None:
    parsed = PdfParser().parse(_make_pdf(["Page one", "Page two"]))

    assert "Page one" in parsed.text
    assert "Page two" in parsed.text
    assert parsed.page_count == 2
    assert [item["page"] for item in parsed.provenance] == [1, 2]
    assert parsed.provenance[0]["char_start"] == 0
    assert parsed.provenance[0]["char_end"] == len("Page one")
    assert parsed.provenance[1]["char_start"] == len("Page one") + 1


def test_pdf_parser_handles_image_only_page_without_fake_text() -> None:
    parsed = PdfParser().parse(_make_pdf([""]))
    assert parsed.page_count == 1
    assert parsed.text == ""
    assert parsed.provenance == [{"page": 1, "char_start": 0, "char_end": 0}]


def test_pdf_parser_rejects_malformed_input() -> None:
    with pytest.raises(DocumentParseError) as exc:
        PdfParser().parse(b"%PDF-1.7\nmalformed")
    assert exc.value.code == "invalid_pdf"


def test_pdf_parser_rejects_encrypted_pdf() -> None:
    with pytest.raises(DocumentParseError) as exc:
        PdfParser().parse(_make_pdf(["secret"], password="test-password"))
    assert exc.value.code == "encrypted_pdf"


def test_pdf_parser_rejects_non_pdf_bytes() -> None:
    with pytest.raises(DocumentParseError):
        PdfParser().parse(b"not a pdf")


def test_pdf_blocks_carry_page_provenance() -> None:
    parsed = PdfParser().parse(_make_pdf(["Page one", "Page two"]))
    assert parsed.blocks
    assert {b.page for b in parsed.blocks} == {1, 2}
    # Every block maps to a real slice of the extracted text.
    for block in parsed.blocks:
        assert parsed.text[block.char_start : block.char_end] == block.text
