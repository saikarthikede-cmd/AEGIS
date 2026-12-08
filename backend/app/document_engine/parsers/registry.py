"""Lazy parser registry for supported formats.

Importing pypdf/python-docx eagerly on every isolated worker startup adds
unnecessary cold-start cost, especially for plain text. Import only the parser
actually needed by the media type.
"""

from app.document_engine.parsers.base import DocumentParser, TextParser


def parser_for(media_type: str) -> DocumentParser:
    if media_type == TextParser.media_type:
        return TextParser()
    if media_type == "application/pdf":
        from app.document_engine.parsers.pdf import PdfParser

        return PdfParser()
    if media_type == "application/vnd.openxmlformats-officedocument.wordprocessingml.document":
        from app.document_engine.parsers.docx import DocxParser

        return DocxParser()
    raise ValueError("parser_not_implemented")
