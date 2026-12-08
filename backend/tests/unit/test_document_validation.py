"""Unit tests for upload validation (the untrusted-content boundary)."""

from __future__ import annotations

import io
import zipfile

import pytest

from app.document_engine.validation import (
    DOCX,
    PDF,
    TXT,
    UploadRejectedError,
    detect_media_type,
    sanitize_filename,
    validate_upload,
)


def _docx_bytes() -> bytes:
    """Build a minimal valid OOXML (zip) container that looks like a DOCX."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("word/document.xml", "<w:document/>")
    return buffer.getvalue()


def test_detects_pdf_by_magic_bytes() -> None:
    assert detect_media_type(b"%PDF-1.7\n...") == PDF


def test_detects_text() -> None:
    assert detect_media_type(b"hello world\n") == TXT


def test_detects_docx() -> None:
    assert detect_media_type(_docx_bytes()) == DOCX


def test_rejects_unknown_binary() -> None:
    assert detect_media_type(b"\x89PNG\r\n\x1a\n\x00\x01\x02") is None


def test_rejects_nul_bytes_as_text() -> None:
    assert detect_media_type(b"abc\x00def") is None


def test_empty_file_is_rejected() -> None:
    with pytest.raises(UploadRejectedError) as exc:
        validate_upload(filename="a.txt", content=b"", max_bytes=100)
    assert exc.value.code == "empty_file"


def test_oversize_file_is_rejected() -> None:
    with pytest.raises(UploadRejectedError) as exc:
        validate_upload(filename="a.txt", content=b"x" * 50, max_bytes=10)
    assert exc.value.code == "payload_too_large"


def test_unsupported_type_is_rejected() -> None:
    with pytest.raises(UploadRejectedError) as exc:
        validate_upload(filename="a.exe", content=b"\x00\x01\x02\x03", max_bytes=100)
    assert exc.value.code == "unsupported_type"


def test_declared_type_mismatch_is_rejected() -> None:
    with pytest.raises(UploadRejectedError) as exc:
        validate_upload(
            filename="a.txt",
            content=b"plain text",
            max_bytes=100,
            claimed_media_type=PDF,
        )
    assert exc.value.code == "type_mismatch"


@pytest.mark.parametrize(
    "claimed",
    [
        None,
        "",
        "application/octet-stream",
        "binary/octet-stream",
        "text/plain",
        "text/plain; charset=utf-8",
        "text/csv",
        "text/markdown",
        "text/x-markdown",
        "application/csv",
    ],
)
def test_generic_and_alias_claims_are_accepted_for_text(claimed: str | None) -> None:
    # Browsers report empty/aliased types for .txt/.md/.csv; these must not be
    # rejected when the bytes are valid text. Regression for the upload 415 bug.
    result = validate_upload(
        filename="notes.md",
        content=b"# Title\nSome markdown text.",
        max_bytes=1000,
        claimed_media_type=claimed,
    )
    assert result.media_type == TXT


def test_specific_conflicting_alias_still_rejected() -> None:
    # A DOCX-typed claim on text bytes is still a genuine mismatch.
    with pytest.raises(UploadRejectedError) as exc:
        validate_upload(
            filename="a.txt",
            content=b"plain text",
            max_bytes=100,
            claimed_media_type=DOCX,
        )
    assert exc.value.code == "type_mismatch"


def test_hash_is_sha256_of_content() -> None:
    import hashlib

    content = b"deterministic content"
    result = validate_upload(filename="a.txt", content=content, max_bytes=100)
    assert result.sha256 == hashlib.sha256(content).hexdigest()
    assert result.media_type == TXT


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("../../etc/passwd", "passwd"),
        ("C:\\Windows\\system32\\evil.txt", "evil.txt"),
        ("normal name.pdf", "normal name.pdf"),
        ("", "unnamed"),
        ("..", "unnamed"),
    ],
)
def test_sanitize_filename_never_returns_a_path(raw: str, expected: str) -> None:
    assert sanitize_filename(raw) == expected


def test_sanitize_filename_strips_control_characters() -> None:
    assert sanitize_filename("bad\x00name\x01.txt") == "badname.txt"
