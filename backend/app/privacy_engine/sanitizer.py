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


def _replacement_for(finding: Finding, vault: TokenVault) -> str:
    if finding.category in SECRET_CATEGORIES:
        return f"[REDACTED:{finding.category.value}]"
    if finding.category in REVERSIBLE_CATEGORIES:
        return vault.token_for(finding.category, finding.match)
    # Defensive: a category that is neither a secret nor reversible is redacted.
    return f"[REDACTED:{finding.category.value}]"


def sanitize(
    text: str,
    report: DetectionReport,
    *,
    vault: TokenVault,
) -> SanitizedResult:
    """Apply redaction/tokenization for all findings in ``report``.

    Overlapping findings are resolved deterministically: earliest start wins; for
    findings sharing a start, the longest span wins. This avoids double-masking
    nested detectors (for example, an IP inside a connection string).
    """
    # Resolve overlaps deterministically: sort by start, then by longest span.
    ordered = sorted(report.findings, key=lambda f: (f.start, -(f.end - f.start)))
    accepted: list[Finding] = []
    cursor = 0
    for finding in ordered:
        if finding.start < cursor:
            continue
        accepted.append(finding)
        cursor = finding.end

    pieces: list[str] = []
    replacements: list[dict[str, int | float | str]] = []
    redacted = tokenized = 0
    last = 0
    for finding in accepted:
        pieces.append(text[last : finding.start])
        replacement = _replacement_for(finding, vault)
        pieces.append(replacement)
        if finding.category in SECRET_CATEGORIES:
            redacted += 1
            action = "redacted"
        else:
            tokenized += 1
            action = "tokenized"
        replacements.append(
            {
                "category": finding.category.value,
                "action": action,
                "start": finding.start,
                "end": finding.end,
                "line": finding.line,
                "detector": finding.detector,
                "confidence": finding.confidence,
            }
        )
        last = finding.end
    pieces.append(text[last:])

    return SanitizedResult(
        text="".join(pieces),
        redacted_count=redacted,
        tokenized_count=tokenized,
        replacements=tuple(replacements),
    )
