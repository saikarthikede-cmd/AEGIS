"""Regression tests for the sourced Indian-name signal."""

from __future__ import annotations

from pathlib import Path

from app.privacy_engine.names import _KNOWN_NAMES


def test_bundled_common_name_lexicon_has_required_minimum() -> None:
    assert len(_KNOWN_NAMES) >= 2_000


def test_lexicon_source_note_exists_and_names_cc_by_source() -> None:
    path = Path(__file__).resolve().parents[3] / "docs" / "NAME_LIST_SOURCE.md"
    text = path.read_text(encoding="utf-8")
    assert "Nemotron-Personas-India" in text
    assert "CC BY 4.0" in text
    assert "all 36" in text
