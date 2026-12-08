"""Isolated parser worker.

Document parsing runs in a short-lived child process so a pathological or
malicious file cannot hang, crash, or exhaust the main application process. The
parent enforces a hard wall-clock timeout and terminates the worker if it is
exceeded. This is defense in depth: the parsers are already bounded, but
third-party libraries (pypdf, python-docx) are the least-trusted code in the
process, so they run at arm's length.

The worker returns only serializable data (never file handles or objects), and
the parent re-validates the shape before handing it to the chunker.

Note: ``spawn`` (the default on Windows) is used explicitly so behaviour is
identical across platforms and no state leaks from the parent.
"""

from __future__ import annotations

import logging
import multiprocessing as mp
from contextlib import suppress
from dataclasses import dataclass
from typing import Any

logger = logging.getLogger(__name__)

# Generous relative to normal parses but bounded so a stuck parse cannot wedge the
# request forever. Uploads are already capped by ``max_upload_mb``.
DEFAULT_PARSE_TIMEOUT_SECONDS = 30.0


class ParserTimeoutError(Exception):
    """The isolated parser exceeded its wall-clock budget."""

    def __init__(self, media_type: str) -> None:
        super().__init__("parser_timeout")
        self.media_type = media_type


class ParserWorkerError(Exception):
    """The isolated parser failed; the message is a safe code, not internals."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class ParsedDocument:
    """Serializable parser output returned to the parent process."""

    text: str
    page_count: int | None
    provenance: list[dict[str, int | str]]
    blocks: list[dict[str, Any]]


def _worker_main(content: bytes, media_type: str, pipe) -> None:  # type: ignore[no-untyped-def]
    """Child entry point. Runs in a separate process; must not raise outward."""
    try:
        from app.document_engine.parsers.base import DocumentParseError
        from app.document_engine.parsers.registry import parser_for

        parser = parser_for(media_type)
        extracted = parser.parse(content)
        pipe.send(
            (
                "ok",
                {
                    "text": extracted.text,
                    "page_count": extracted.page_count,
                    "provenance": extracted.provenance,
                    "blocks": [
                        {
                            "text": b.text,
                            "char_start": b.char_start,
                            "char_end": b.char_end,
                            "page": b.page,
                            "heading_level": b.heading_level,
                            "kind": b.kind,
                        }
                        for b in extracted.blocks
                    ],
                },
            )
        )
    except Exception as exc:  # noqa: BLE001 - normalize every failure to a code
        from app.document_engine.parsers.base import DocumentParseError

        code = (
            exc.code
            if isinstance(exc, DocumentParseError)
            else "parser_not_implemented"
            if isinstance(exc, ValueError) and str(exc) == "parser_not_implemented"
            else "parse_failed"
        )
        with suppress(Exception):
            pipe.send(("error", code))
    finally:
        pipe.close()


def run_parser_isolated(
    content: bytes,
    media_type: str,
    *,
    timeout_seconds: float = DEFAULT_PARSE_TIMEOUT_SECONDS,
) -> ParsedDocument:
    """Parse ``content`` in a child process, enforcing ``timeout_seconds``.

    Raises :class:`ParserTimeoutError` if the worker overruns and
    :class:`ParserWorkerError` for any parser failure (with a safe code).
    """
    context = mp.get_context("spawn")
    parent_conn, child_conn = context.Pipe(duplex=False)
    process = context.Process(
        target=_worker_main, args=(content, media_type, child_conn), daemon=True
    )
    process.start()
    child_conn.close()  # parent keeps only the read end

    try:
        if not parent_conn.poll(timeout_seconds):
            raise ParserTimeoutError(media_type)
        try:
            status, payload = parent_conn.recv()
        except EOFError as exc:
            raise ParserWorkerError("parse_failed") from exc
    finally:
        parent_conn.close()
        if process.is_alive():
            process.terminate()
        process.join(timeout=5)
        if process.is_alive():  # pragma: no cover - terminate should suffice
            process.kill()

    if status == "error":
        raise ParserWorkerError(str(payload))
    data = payload
    if not isinstance(data, dict) or not isinstance(data.get("text"), str):
        raise ParserWorkerError("parse_failed")
    return ParsedDocument(
        text=data["text"],
        page_count=data.get("page_count"),
        provenance=list(data.get("provenance", [])),
        blocks=list(data.get("blocks", [])),
    )
