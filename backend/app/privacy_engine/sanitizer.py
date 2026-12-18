"""Deterministic sanitization.

Two strategies, chosen per detection category:

- **Secrets** (see ``SECRET_CATEGORIES``) are irreversibly redacted to a fixed
  ``[REDACTED:<category>]`` marker. The original value is destroyed and never
  recovered.
- **Reversible PII** (see ``REVERSIBLE_CATEGORIES``) is replaced with a stable
  local token via the :class:`TokenVault`, so the same value maps to the same
  token within a workspace (useful for local correlation and later reconstruction)
  without revealing the value.

Sanitization is span-based on the detected findings, so it is deterministic and
does not depend on an LLM.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.privacy_engine.contracts import (
    REVERSIBLE_CATEGORIES,
    SECRET_CATEGORIES,
    Category,
    DetectionReport,
    Finding,
)
from app.privacy_engine.tokenmap import TokenVault


@dataclass(frozen=True)
class SanitizedResult:
    """Outcome of sanitizing one text body."""

    text: str
    redacted_count: int
    tokenized_count: int
    replacements: tuple[dict[str, int | float | str], ...]


def _replacement_for(category: Category, value: str, vault: TokenVault) -> str:
    if category in SECRET_CATEGORIES:
        return f"[REDACTED:{category.value}]"
    if category in REVERSIBLE_CATEGORIES:
        return vault.token_for(category, value)
    # Defensive: a category that is neither a secret nor reversible is redacted.
    return f"[REDACTED:{category.value}]"


def _strength(finding: Finding) -> tuple[int, int]:
    """Rank a finding for choosing the mask of a merged overlap.

    Secrets rank above reversible PII; within the same tier the longer span
    wins. Ties fall back to the earliest start so the choice is deterministic.
    """
    secret_rank = 0 if finding.category in SECRET_CATEGORIES else 1
    return (secret_rank, -(finding.end - finding.start))


def _merge_overlaps(findings: tuple[Finding, ...]) -> list[tuple[int, int, Finding]]:
    """Merge overlapping findings into one span each.

    Overlapping spans are unioned and masked with the strongest finding
    (secret beats reversible, then the longer span), so no part of any finding
    is left visible. Findings that merely touch are kept separate.
    """
    ordered = sorted(findings, key=lambda f: (f.start, -(f.end - f.start), f.end))
    merged: list[tuple[int, int, Finding]] = []
    for finding in ordered:
        if merged and finding.start < merged[-1][1]:
            start, end, strongest = merged[-1]
            end = max(end, finding.end)
            if _strength(finding) < _strength(strongest):
                strongest = finding
            merged[-1] = (start, end, strongest)
        else:
            merged.append((finding.start, finding.end, finding))
    return merged


def sanitize(
    text: str,
    report: DetectionReport,
    *,
    vault: TokenVault,
) -> SanitizedResult:
    """Apply redaction/tokenization for all findings in ``report``.

    Overlapping findings are resolved deterministically by merging them into a
    single span: the union is masked with the strongest category (secret beats
    reversible, then the longer finding). This prevents a weaker overlapping
    finding from leaving part of a stronger value visible.
    """
    pieces: list[str] = []
    replacements: list[dict[str, int | float | str]] = []
    redacted = tokenized = 0
    last = 0
    for start, end, representative in _merge_overlaps(report.findings):
        value = text[start:end]
        pieces.append(text[last:start])
        replacement = _replacement_for(representative.category, value, vault)
        pieces.append(replacement)
        if representative.category in SECRET_CATEGORIES:
            redacted += 1
            action = "redacted"
        else:
            tokenized += 1
            action = "tokenized"
        replacements.append(
            {
                "category": representative.category.value,
                "action": action,
                "start": start,
                "end": end,
                "line": representative.line,
                "detector": representative.detector,
                "confidence": representative.confidence,
            }
        )
        last = end
    pieces.append(text[last:])

    return SanitizedResult(
        text="".join(pieces),
        redacted_count=redacted,
        tokenized_count=tokenized,
        replacements=tuple(replacements),
    )
