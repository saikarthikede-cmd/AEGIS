"""Unit tests for the masked-download filename helper."""

from __future__ import annotations

import pytest

from app.privacy_engine.service import masked_download_name


@pytest.mark.parametrize(
    ("original", "expected"),
    [
        ("notes.txt", "notes.masked.txt"),
        ("report.TXT", "report.masked.txt"),
        ("architecture.md", "architecture.masked.txt"),
        ("server.log", "server.masked.txt"),
        ("noextension", "noextension.masked.txt"),
        # Path components and control characters are stripped, never returned.
        ("..\\..\\escape.txt", "escape.masked.txt"),
        ("/etc/passwd", "passwd.masked.txt"),
        ("weird\x00name.txt", "weirdname.masked.txt"),
        ("", "unnamed.masked.txt"),
    ],
)
def test_masked_download_name_is_safe_and_flagged(original: str, expected: str) -> None:
    name = masked_download_name(original)
    assert name == expected
    assert name.endswith(".masked.txt")
    assert "/" not in name and "\\" not in name
    assert "\x00" not in name
