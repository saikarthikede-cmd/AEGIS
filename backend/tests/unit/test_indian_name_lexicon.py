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


def test_common_words_titles_and_places_are_filtered_from_the_signal() -> None:
    """Common words, job titles, cities and states must not be name signals."""
    for word in (
        "the",
        "see",
        "contact",
        "manager",
        "doctor",
        "specialist",
        "chennai",
        "delhi",
        "tamil",
        "punjab",
        "tripura",
        "road",
        "nagar",
    ):
        assert word not in _KNOWN_NAMES, word


def test_stoplist_keeps_real_given_names_and_surnames() -> None:
    """Filtering the lexicon must not remove real name tokens."""
    for word in ("asha", "verma", "rohit", "meera", "nair", "kavya", "menon", "arjun"):
        assert word in _KNOWN_NAMES, word
