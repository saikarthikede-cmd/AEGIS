"""Deterministic local detectors.

Each recognizer returns candidate spans; category-specific validators (Luhn for
cards, mod-97 for IBAN, entropy for secrets) reduce false positives. No detector
performs network I/O or executes document content.
"""

from __future__ import annotations

import math
import re
from collections import Counter

from app.privacy_engine.contracts import Category, Finding

# --- compiled patterns -------------------------------------------------------
_PRIVATE_KEY_MARKER = re.compile(
    r"-----(?P<kind>BEGIN|END) (?P<algorithm>(?:RSA |EC |OPENSSH |DSA |PGP )?PRIVATE KEY)-----"
)
_AWS_ACCESS_KEY = re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")
_GITHUB_TOKEN = re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}\b")
_SLACK_TOKEN = re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}\b")
_BEARER = re.compile(r"\bBearer\s+([A-Za-z0-9._\-+/=]{16,})", re.IGNORECASE)
_JWT = re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b")
_API_KEY = re.compile(
    r"\b(?:sk|pk|rk|api|key|token)[-_]?(?:live|test|proj)?[-_][A-Za-z0-9]{20,}\b",
    re.IGNORECASE,
)
_CONNECTION_STRING = re.compile(
    r"\b(?:postgres(?:ql)?|mysql|mongodb(?:\+srv)?|redis|mssql|amqp)://"
    r"[^\s:@/]+:[^\s@/]+@[^\s]+",
    re.IGNORECASE,
)
_PASSWORD_ASSIGNMENT = re.compile(
    r"(?i)\b[\"']?(?:password|passwd|pwd|secret|api[_\- ]?key|access[_\- ]?token"
    r"|client[_\- ]?secret)[\"']?\s*[:=]\s*[\"']?"
    r"(?!(?:\[REDACTED:[a-z0-9_]+\]|\[\[AEGIS:TOKEN:[0-9a-f]+\]\])(?![^\s\"',;}\].)]))"
    r"(\[DEMO[ \t]+[^\]\r\n]{1,100}\]|[^\s\"',;}\]]{4,})"
)
_DEMO_CREDENTIAL = re.compile(r"(?i)\[DEMO[ \t]+[a-z0-9_ -]{1,80} (?:key|token|password|secret)\]")
# Restrict names to explicit contact and business contexts to avoid masking headings.
_NAME_PART = r"[A-Z][a-zA-Z'’-]{1,48}"
_CONTACT = re.compile(
    rf"\b(?i:contact|owner|author|name)(?:[ \t]+(?:was|is)|[:,])?[ \t]+"
    rf"({_NAME_PART}(?:[ \t]+{_NAME_PART}){{1,3}})\b"
)
_ORGANIZATION = re.compile(
    rf"\b({_NAME_PART}(?:[ \t]+{_NAME_PART}){{0,3}}"
    r"(?:[ \t]+(?:Payments|Systems|Technologies|Solutions|Inc|Ltd|LLC|Corp)"
    r"|(?=[ \t]+(?:billing platform|payment gateway|billing system))))\b"
)
_ISO_DATE = re.compile(r"\b\d{4}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01])\b")
_EMAIL = re.compile(
    r"(?<![A-Za-z0-9._%+\-])[A-Za-z0-9._%+\-]{1,64}@"
    r"(?:[A-Za-z0-9](?:[A-Za-z0-9\-]{0,61}[A-Za-z0-9])?\.)+"
    r"[A-Za-z]{2,63}(?![A-Za-z0-9\-])"
)
_PHONE = re.compile(r"(?<!\d)(?:\+?\d{1,3}[ .\-]?)?(?:\(?\d{3}\)?[ .\-]?)\d{3}[ .\-]?\d{4}(?!\d)")
_IPV4 = re.compile(
    r"\b(?:10(?:\.\d{1,3}){3}|192\.168(?:\.\d{1,3}){2}|"
    r"172\.(?:1[6-9]|2\d|3[01])(?:\.\d{1,3}){2})\b"
)
_CARD = re.compile(r"(?<!\d)(?:\d[ -]?){15}\d(?!\d)")
_IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?:[ ]?[A-Z0-9]{2,4}){3,8}\b")
_SSN = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
# Entropy candidates: long base64/hex-ish tokens not already covered above.
_ENTROPY_CANDIDATE = re.compile(r"\b[A-Za-z0-9+/=_\-]{24,}\b")
# AEGIS's own sanitization placeholders are safe by construction; never re-flag
# them as secrets/PII (doing so would make every sanitized payload fail policy).
_AEGIS_TOKEN = re.compile(r"\[\[AEGIS:TOKEN:[0-9a-f]{32}\]\]")

_LUHN_MIN = 13


def _find_private_keys(text: str) -> list[Finding]:
    """Find complete private-key blocks in linear time.

    A lazy ``BEGIN.*?END`` regex rescans the remaining input for every unmatched
    BEGIN marker and is quadratic on adversarial documents. This marker scan only
    visits each match once and accepts a block only when its END algorithm agrees.
    """
    findings: list[Finding] = []
    pending_start: int | None = None
    pending_algorithm: str | None = None
    for marker in _PRIVATE_KEY_MARKER.finditer(text):
        kind = marker.group("kind")
        algorithm = marker.group("algorithm")
        if kind == "BEGIN":
            if pending_start is None:
                pending_start = marker.start()
                pending_algorithm = algorithm
        elif pending_start is not None and algorithm == pending_algorithm:
            findings.append(
                Finding(
                    category=Category.PRIVATE_KEY,
                    start=pending_start,
                    end=marker.end(),
                    detector="private_key",
                    confidence=0.99,
                    line=_line_of(text, pending_start),
                    match=text[pending_start : marker.end()],
                )
            )
            pending_start = None
            pending_algorithm = None
    return findings


def _line_of(text: str, start: int) -> int:
    return text.count("\n", 0, start) + 1


def _shannon_entropy(value: str) -> float:
    if not value:
        return 0.0
    counts = Counter(value)
    length = len(value)
    return -sum((n / length) * math.log2(n / length) for n in counts.values())


def _luhn_valid(digits: str) -> bool:
    total = 0
    reverse = digits[::-1]
    for index, char in enumerate(reverse):
        n = int(char)
        if index % 2 == 1:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return total % 10 == 0


def _iban_valid(value: str) -> bool:
    compact = re.sub(r"\s", "", value).upper()
    if not (15 <= len(compact) <= 34):
        return False
    rearranged = compact[4:] + compact[:4]
    converted = "".join(str(int(ch, 36)) if ch.isalpha() else ch for ch in rearranged)
    try:
        return int(converted) % 97 == 1
    except ValueError:
        return False


def _find_all(
    pattern: re.Pattern[str],
    text: str,
    category: Category,
    detector: str,
    confidence: float,
    *,
    group: int = 0,
) -> list[Finding]:
    findings: list[Finding] = []
    for match in pattern.finditer(text):
        start, end = match.span(group)
        findings.append(
            Finding(
                category=category,
                start=start,
                end=end,
                detector=detector,
                confidence=confidence,
                line=_line_of(text, start),
                match=text[start:end],
            )
        )
    return findings


def detect(text: str) -> list[Finding]:
    """Return all findings for ``text``. Order is by start offset."""
    if not text:
        return []

    findings: list[Finding] = []
    findings += _find_private_keys(text)
    findings += _find_all(_AWS_ACCESS_KEY, text, Category.AWS_ACCESS_KEY, "aws_key", 0.95)
    findings += _find_all(_GITHUB_TOKEN, text, Category.GITHUB_TOKEN, "github_token", 0.95)
    findings += _find_all(_SLACK_TOKEN, text, Category.SLACK_TOKEN, "slack_token", 0.95)
    findings += _find_all(_JWT, text, Category.JWT, "jwt", 0.9)
    findings += _find_all(_BEARER, text, Category.BEARER_TOKEN, "bearer", 0.9, group=1)
    findings += _find_all(_API_KEY, text, Category.API_KEY, "api_key", 0.8)
    findings += _find_all(
        _CONNECTION_STRING, text, Category.CONNECTION_STRING, "connection_string", 0.9
    )
    assignments = _find_all(
        _PASSWORD_ASSIGNMENT, text, Category.PASSWORD_ASSIGNMENT, "password_assignment", 0.8,
        group=1,
    )
    findings += assignments
    assigned = {f.start for f in assignments}
    findings.extend(
        f for f in _find_all(
            _DEMO_CREDENTIAL, text, Category.PASSWORD_ASSIGNMENT, "demo_credential", 0.9
        ) if f.start not in assigned
    )
    findings += _find_all(_CONTACT, text, Category.PERSON, "contact_name", 0.7, group=1)
    findings += _find_all(_ORGANIZATION, text, Category.ORGANIZATION, "organization", 0.6)
    findings += _find_all(_ISO_DATE, text, Category.DATE, "iso_date", 0.9)
    findings += _find_all(_EMAIL, text, Category.EMAIL, "email", 0.6)
    findings += _find_all(_SSN, text, Category.SSN, "ssn", 0.7)
    findings += _find_all(_IPV4, text, Category.IPV4_PRIVATE, "ipv4_private", 0.7)

    # Phone numbers are low-confidence; skip any span already claimed by a
    # stronger detector (e.g. the digit run inside a Slack or bearer token).
    strong_spans = [(f.start, f.end) for f in findings]
    for match in _PHONE.finditer(text):
        if not _plausible_phone(match.group(0)):
            continue
        if any(start <= match.start() and match.start() < end for start, end in strong_spans):
            continue
        findings.append(
            Finding(
                category=Category.PHONE,
                start=match.start(),
                end=match.end(),
                detector="phone",
                confidence=0.4,
                line=_line_of(text, match.start()),
                match=match.group(0),
            )
        )

    # Validated detectors.
    for match in _CARD.finditer(text):
        digits = re.sub(r"[ -]", "", match.group(0))
        if len(digits) >= _LUHN_MIN and _luhn_valid(digits):
            findings.append(
                Finding(
                    category=Category.CREDIT_CARD,
                    start=match.start(),
                    end=match.end(),
                    detector="credit_card_luhn",
                    confidence=0.9,
                    line=_line_of(text, match.start()),
                    match=match.group(0),
                )
            )

    for match in _IBAN.finditer(text):
        if _iban_valid(match.group(0)):
            findings.append(
                Finding(
                    category=Category.IBAN,
                    start=match.start(),
                    end=match.end(),
                    detector="iban_mod97",
                    confidence=0.85,
                    line=_line_of(text, match.start()),
                    match=match.group(0),
                )
            )

    # High-entropy secrets: long tokens with no spaces and high Shannon entropy,
    # excluding spans already claimed by a stronger detector, AEGIS's own
    # sanitization tokens, and ordinary prose.
    claimed = [(f.start, f.end) for f in findings]
    aegis_spans = [m.span() for m in _AEGIS_TOKEN.finditer(text)]
    for match in _ENTROPY_CANDIDATE.finditer(text):
        value = match.group(0)
        if any(start <= match.start() < end for start, end in claimed):
            continue
        if any(start <= match.start() < end for start, end in aegis_spans):
            continue
        if _looks_like_prose(value):
            continue
        if _shannon_entropy(value) >= 3.5 and _has_mixed_classes(value):
            findings.append(
                Finding(
                    category=Category.HIGH_ENTROPY_SECRET,
                    start=match.start(),
                    end=match.end(),
                    detector="entropy",
                    confidence=0.5,
                    line=_line_of(text, match.start()),
                    match=value,
                )
            )

    return sorted(findings, key=lambda f: (f.start, f.end))


def _looks_like_prose(value: str) -> bool:
    """Heuristic guard against flagging ordinary long words/identifiers."""
    letters = sum(ch.isalpha() for ch in value)
    return letters == len(value) and value.islower()


def _plausible_phone(value: str) -> bool:
    """Reject long unseparated digit runs (e.g. order numbers) as phone numbers."""
    digits = re.sub(r"\D", "", value)
    has_separator = any(ch in " ()+-." for ch in value)
    if not has_separator:
        # Unseparated numbers are only plausible as phones if short (<=11 digits).
        return 7 <= len(digits) <= 11
    return 8 <= len(digits) <= 15


def _has_mixed_classes(value: str) -> bool:
    """A likely secret mixes character classes; plain prose does not."""
    has_lower = any(ch.islower() for ch in value)
    has_upper = any(ch.isupper() for ch in value)
    has_digit = any(ch.isdigit() for ch in value)
    return sum((has_lower, has_upper, has_digit)) >= 2
