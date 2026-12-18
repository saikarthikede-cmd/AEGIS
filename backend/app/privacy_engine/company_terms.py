"""Application-scoped company / project word list matching (v1.2).

The list is configured by the user and applies to all workspaces. This module
holds only the *matching* logic and an in-process registry; persistent encrypted
storage and the HTTP routes are added in task D5. It never performs I/O and never
logs a term.

Matching rules (per the v1.2 spec):
- case-insensitive (Unicode NFKC normalised),
- whole words only,
- any run of whitespace inside a term matches any run of whitespace,
- possessives (``Acme's``) match the base term.

The algorithm tokenises the text once and indexes terms by their first word, so
matching is linear in the input for a realistic list.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable

from app.privacy_engine.contracts import Category, Finding

MAX_COMPANY_TERMS = 5_000
MAX_COMPANY_TERM_LENGTH = 200

# Word tokens: runs of letters/digits, no underscore. Apostrophe-splitting means
# "Acme's" tokenises as ("Acme", "s") and a bare "Acme" term still matches.
_TOKEN = re.compile(r"[^\W_]+", re.UNICODE)


def _normalise_word(word: str) -> str:
    return unicodedata.normalize("NFKC", word).casefold()


def _term_tokens(term: str) -> tuple[str, ...]:
    return tuple(_normalise_word(token) for token in _TOKEN.findall(term))


class _CompanyTermIndex:
    """First-word index of normalised term token sequences."""

    def __init__(self, terms: Iterable[str]) -> None:
        self._by_first: dict[str, list[tuple[str, ...]]] = {}
        self._raw: list[str] = []
        for term in terms:
            cleaned = term.strip()
            if not cleaned or len(cleaned) > MAX_COMPANY_TERM_LENGTH:
                continue
            tokens = _term_tokens(cleaned)
            if not tokens:
                continue
            if len(self._raw) >= MAX_COMPANY_TERMS:
                break
            self._raw.append(cleaned)
            self._by_first.setdefault(tokens[0], []).append(tokens)

    def __bool__(self) -> bool:
        return bool(self._raw)

    @property
    def terms(self) -> list[str]:
        return list(self._raw)

    def find(self, text: str) -> list[Finding]:
        if not self._by_first:
            return []
        tokens = [(m.group(0), m.start(), m.end(), _normalise_word(m.group(0)))
                  for m in _TOKEN.finditer(text)]
        findings: list[Finding] = []
        for index, (_raw, start, _end, norm) in enumerate(tokens):
            candidates = self._by_first.get(norm)
            if not candidates:
                continue
            for sequence in candidates:
                length = len(sequence)
                if index + length > len(tokens):
                    continue
                if all(tokens[index + offset][3] == sequence[offset] for offset in range(length)):
                    match_end = tokens[index + length - 1][2]
                    value = text[start:match_end]
                    findings.append(
                        Finding(
                            category=Category.COMPANY_TERM,
                            start=start,
                            end=match_end,
                            detector="company_term",
                            confidence=0.9,
                            line=text.count("\n", 0, start) + 1,
                            match=value,
                        )
                    )
        return findings


_index: _CompanyTermIndex = _CompanyTermIndex(())


def set_company_terms(terms: Iterable[str]) -> None:
    """Replace the in-process company term registry (validated, duplicates ignored)."""
    seen: set[str] = set()
    unique: list[str] = []
    for term in terms:
        cleaned = term.strip()
        key = _normalise_word(cleaned)
        if not cleaned or key in seen:
            continue
        seen.add(key)
        unique.append(cleaned)
    global _index
    _index = _CompanyTermIndex(unique)


def registered_company_terms() -> list[str]:
    return _index.terms


def detect_company_terms(text: str) -> list[Finding]:
    """Return COMPANY_TERM findings for the registered terms; empty if none."""
    if not text:
        return []
    return _index.find(text)
