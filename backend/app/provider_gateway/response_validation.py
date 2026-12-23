"""Response validation: external output is untrusted data, never instructions.

Checks for (a) leaked secrets/PII the payload should not have contained, (b)
prompt-injection style instructions, and (c) missing content. It classifies the
response as ``verified`` / ``suggested`` / ``unsupported`` but never executes it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.privacy_engine.contracts import SECRET_CATEGORIES
from app.privacy_engine.detectors import detect

_INJECTION_PATTERNS = (
    re.compile(r"ignore (?:all )?previous instructions", re.IGNORECASE),
    re.compile(r"disregard (?:the )?(?:above|previous)", re.IGNORECASE),
    re.compile(r"exfiltrate|send .* to https?://", re.IGNORECASE),
    re.compile(r"run (?:the )?(?:following )?(?:command|script)", re.IGNORECASE),
    re.compile(r"<\s*/?\s*(?:system|assistant)\s*>", re.IGNORECASE),
)


@dataclass(frozen=True)
class ValidationResult:
    status: str  # verified | suggested | unsupported
    leak_categories: tuple[str, ...] = ()
    injection_signals: tuple[str, ...] = ()
    notes: tuple[str, ...] = field(default_factory=tuple)


def validate_response(text: str) -> ValidationResult:
    """Inspect external output. Never raises; returns a classification."""
    if not text or not text.strip():
        return ValidationResult(status="unsupported", notes=("empty_response",))

    findings = detect(text)
    secret_categories = tuple(
        sorted(
            {
                finding.category.value
                for finding in findings
                if finding.category in SECRET_CATEGORIES
            }
        )
    )
    reversible_categories = tuple(
        sorted(
            {
                finding.category.value
                for finding in findings
                if finding.category not in SECRET_CATEGORIES
            }
        )
    )
    injection_signals = tuple(
        pattern.pattern for pattern in _INJECTION_PATTERNS if pattern.search(text)
    )

    notes: list[str] = []
    if secret_categories:
        notes.append("response_contains_secret_patterns")
    if reversible_categories:
        notes.append("response_contains_reversible_personal_data")
    if injection_signals:
        notes.append("possible_prompt_injection")

    if injection_signals or secret_categories:
        return ValidationResult(
            status="unsupported",
            leak_categories=secret_categories,
            injection_signals=injection_signals,
            notes=tuple(notes),
        )
    return ValidationResult(
        status="suggested",
        leak_categories=(),
        injection_signals=injection_signals,
        notes=tuple(notes or ["requires_local_review"]),
    )
