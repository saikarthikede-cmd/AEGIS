"""Unit tests for application-scoped company/project word-list matching (D5 logic)."""

from __future__ import annotations

from app.privacy_engine.company_terms import (
    detect_company_terms,
    registered_company_terms,
    set_company_terms,
)
from app.privacy_engine.contracts import Category


def _matches(text: str) -> list[str]:
    return [f.match for f in detect_company_terms(text)]


def test_registered_terms_match_case_insensitively() -> None:
    set_company_terms(["Zentrix Logistics"])
    assert _matches("The client, ZENTRIX LOGISTICS, expects delivery.") == ["ZENTRIX LOGISTICS"]
    assert _matches("zentrix logistics renewed.") == ["zentrix logistics"]


def test_whole_word_matching_only() -> None:
    set_company_terms(["Kestrel"])
    assert _matches("Project Kestrel moves on.") == ["Kestrel"]
    # A word merely containing the term must not match.
    assert _matches("The kestrelly bird flew.") == []


def test_whitespace_runs_inside_a_term() -> None:
    set_company_terms(["Bluepeak Insurance"])
    assert _matches("Bluepeak   Insurance renewed.") == ["Bluepeak   Insurance"]
    assert _matches("Bluepeak\tInsurance renewed.") == ["Bluepeak\tInsurance"]


def test_possessive_matches_base_term() -> None:
    set_company_terms(["Zentrix"])
    assert _matches("Zentrix's contract renews.") == ["Zentrix"]


def test_duplicates_and_blanks_are_ignored() -> None:
    set_company_terms(["Acme", "acme", "  ", "Acme"])
    assert registered_company_terms() == ["Acme"]


def test_unicode_nfkc_normalisation() -> None:
    set_company_terms(["Café Nine"])
    # Full-width 'Café' normalises to the same term.
    assert _matches("Caf\u00e9 Nine opened.") == ["Caf\u00e9 Nine"]


def test_matches_carry_company_term_category() -> None:
    set_company_terms(["Project Kestrel"])
    findings = detect_company_terms("Project Kestrel moves billing.")
    assert findings
    assert all(f.category is Category.COMPANY_TERM for f in findings)


def test_no_terms_registered_matches_nothing() -> None:
    set_company_terms([])
    assert detect_company_terms("Zentrix Logistics is here.") == []
