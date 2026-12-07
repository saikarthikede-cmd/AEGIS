"""Parser registry for currently implemented formats."""

from app.document_engine.parsers.base import DocumentParser, TextParser
from app.document_engine.parsers.docx import DocxParser
from app.document_engine.parsers.pdf import PdfParser

_PARSERS: dict[str, DocumentParser] = {
    TextParser.media_type: TextParser(),
    DocxParser.media_type: DocxParser(),
    PdfParser.media_type: PdfParser(),
}


def parser_for(media_type: str) -> DocumentParser:
    try:
        return _PARSERS[media_type]
    except KeyError as exc:
        raise ValueError("parser_not_implemented") from exc
