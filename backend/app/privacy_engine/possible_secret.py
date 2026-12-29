"""Safety net: mask secret-looking values that sit near a credential word.

The exact rules in ``detectors.py`` know formats. This module does not: when a
credential word is on the same line, on the line before, or in the header of the
table a row belongs to, any value that *looks* like a secret is reported as
``POSSIBLE_SECRET``. It is a guess, so the category is reversible and the user
can show the value for one send.

Every step visits each character a bounded number of times, so the scan stays
linear in the input length.
"""

from __future__ import annotations

import re

# Long words are unambiguous enough to count anywhere, including inside an
# identifier (PGPASSWORD, clientSecret, apitoken). "secretary" is not a secret.
_LONG_WORD = re.compile(
    r"(?i)passwo?r?d|passwd|pwd|passcode|pass[ _-]?phrase|secret(?!ar)|credential|"
    r"token|api[ _-]?key"
)
# Short words need a word boundary, a separator or a camel-case join, so that
# "compass", "bypass" and "passenger" do not count.
_SHORT_WORD = re.compile(
    r"(?<![A-Za-z])(?i:pw|pass|login|log-?in)(?![a-z])"
    r"|(?<=[a-z])(?:Pw|Pass|Login)(?![a-z])"
    r"|(?<![A-Za-z])(?i:db|smtp|ftp|sftp|ssh|admin|root|user|mail|redis|mysql|pg|auth|app|wifi)"
    r"(?i:pass|pw)(?![a-z])"
)

# A quoted value (the quote must open a word, so apostrophes do not count), or an
# unquoted run that stops before ``="`` / ``:"`` so the quoted value stays whole.
_CHUNK = re.compile(
    r"(?<![A-Za-z0-9])(?:\"[^\"\r\n]{1,200}\"|'[^'\r\n]{1,200}'|`[^`\r\n]{1,200}`)(?![A-Za-z0-9])"
    r"|(?:[^\s=:]|[=:](?![\"'`]))+[=:]?"
)
_WORD = re.compile(r"\S+")
_LEADING = "([{<\"'`*|,;:="
_TRAILING = ".,;:)]}>\"'`|="
_OPEN_TAG = re.compile(r"^<[A-Za-z][^<>]{0,100}>")
_CLOSE_TAG = re.compile(r"</[A-Za-z][^<>]{0,100}>$")
_ASSIGNMENT = re.compile(r"^-{0,2}\$?[A-Za-z_][A-Za-z0-9_.\-\[\]]{0,63}(?::=|=>|=|:(?!//))")

_MARKER = re.compile(r"\[\[AEGIS:TOKEN:[0-9a-f]+\]\]|\[REDACTED:[a-z0-9_]+\]")
_PLACEHOLDER = re.compile(
    r"(?i)^(?:<.*>|\{\{.*\}\}|\$\{.*\}?|\$\(.*|\$[A-Za-z_][A-Za-z0-9_]*|%[A-Za-z_]+%|"
    r"\$env:.*|[*•●#x.\-_]+|your[-_].*|change[-_]?me.*|placeholder|example)$"
)
_REFERENCE = re.compile(
    r"^(?:process\.env|os\.environ|os\.getenv|getenv|env|ENV|System\.getenv|config|settings|"
    r"secrets|vars|self|this)[.\[(]"
)
# A call or index expression such as get_token(user) or request.headers["x"].
_CALL = re.compile(r"^[A-Za-z_][A-Za-z0-9_.]*[(\[].*")
_URL = re.compile(r"(?i)^(?:[a-z][a-z0-9+.\-]{1,20}://|www\.)")
_URL_CREDENTIALS = re.compile(r"(?i)^[a-z][a-z0-9+.\-]{1,20}://[^/\s@]*:[^/\s@]+@")
_PATH = re.compile(
    r"^(?:~?/|\.{1,2}[/\\]|[A-Za-z]:[\\/]|\\\\)"
    r"|(?i:\.(?:env|ya?ml|json|toml|ini|cfg|conf|config|properties|xml|txt|md|csv|py|js|ts|tsx|"
    r"java|go|rs|rb|php|sh|ps1|pem|key|crt|pfx|log|pdf|docx?|xlsx?|html?|sql|lock))$"
)
_DATE_TIME = re.compile(
    r"(?i)^(?:\d{1,4}[-/.]\d{1,2}[-/.]\d{1,4}(?:[T ][\d:.+Z\-]+)?|"
    r"\d{1,2}:\d{2}(?::\d{2})?(?:am|pm)?|"
    r"\d{1,2}[-/ ]?(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*[-/ ,]?\d{0,4}|"
    r"(?:q[1-4]|fy|h[12])[-/ ']?\d{2,4}(?:-\d{2,4})?)$"
)
_VERSION = re.compile(r"(?i)^(?:v|version)?\d+(?:\.\d+){1,4}(?:[-+][a-z0-9.]{1,20})?$")
# "90-day", "8-character", "2nd", "24h", "256-bit", "10MB".
_QUANTITY = re.compile(
    r"(?i)^\d{1,6}(?:\.\d+)?[-]?(?:st|nd|rd|th|s|m|h|d|x|k|ms|kb|mb|gb|am|pm|day|days|week|weeks|"
    r"month|months|year|years|hour|hours|hr|hrs|min|mins|minute|minutes|second|seconds|sec|secs|"
    r"char|chars|character|characters|digit|digits|bit|bits|byte|bytes|word|words|letter|letters|"
    r"time|times|factor|step|steps|user|users|attempt|attempts)\+?$"
)
_TECH_NAME = re.compile(
    r"(?i)^(?:sha|aes|rsa|rs|hs|es|ps|utf|tls|ssl|oauth|base|md|http|ipv|x|win|windows|log4j|"
    r"ed|ec|s|k8s|web|auth|log|p|level|tier|phase|step|line|page|port|error|code)"
    r"[-_.]?\d{1,4}(?:\.\d+)?(?:-[a-z]{1,6})?$"
)
_TICKET = re.compile(r"^(?:[A-Z]{2,10}-\d{1,8}|(?:INC|REQ|CHG|PRB|TKT|SR)\d{4,10}|#\d+)$")
_PHRASE_MARK = re.compile(r"[0-9!@#$%^&*=+~|]")
_WORD_JOINERS = re.compile(r"[-_./\\'’&+:,]+")


def has_credential_word(line: str) -> bool:
    return bool(_LONG_WORD.search(line) or _SHORT_WORD.search(line))


def is_plain_words(value: str) -> bool:
    """Ordinary words, possibly joined: created_at, multi-factor, read/write."""
    parts = [p for p in _WORD_JOINERS.split(value.rstrip("?!")) if p]
    return bool(parts) and all(
        p.isalpha() and (p.islower() or p.isupper() or p.istitle() or _is_camel(p))
        for p in parts
    )


def _is_camel(part: str) -> bool:
    # Camel case with humps of at least two letters: sessionToken, PayNow.
    return re.fullmatch(r"[A-Z]?[a-z]+(?:[A-Z][a-z]+)+", part) is not None


def looks_secret(value: str) -> bool:
    """At least 6 characters mixing letters with digits or symbols."""
    if len(value) < 6:
        return False
    if not any(c.isalpha() for c in value):
        return False
    if all(c.isalpha() or c.isspace() for c in value):
        return False
    if _PLACEHOLDER.match(value) or _REFERENCE.match(value) or _CALL.match(value):
        return False
    if _URL.match(value):
        return bool(_URL_CREDENTIALS.match(value))
    if _PATH.search(value) or _DATE_TIME.match(value) or _VERSION.match(value):
        return False
    if _QUANTITY.match(value) or _TECH_NAME.match(value) or _TICKET.match(value):
        return False
    if is_plain_words(value):
        return False
    lowered = value.lower()
    # A lower-case identifier that itself names a credential (s3_secret_key) is
    # a setting name, not the value of one.
    return not (
        re.fullmatch(r"[a-z0-9_.]+", value)
        and ("_" in value or "." in value)
        and has_credential_word(lowered)
    )


def _trim(text: str, start: int, end: int) -> tuple[int, int]:
    """Drop wrappers, tags and a ``name=`` prefix from a chunk."""
    quoted = end - start >= 2 and text[start] in "\"'`" and text[end - 1] == text[start]
    if quoted:
        return start + 1, end - 1
    while True:
        chunk = text[start:end]
        opening = _OPEN_TAG.match(chunk)
        if opening:
            start += opening.end()
            continue
        closing = _CLOSE_TAG.search(chunk)
        if closing:
            end = start + closing.start()
            continue
        assignment = _ASSIGNMENT.match(chunk)
        if assignment and assignment.end() < len(chunk) and not _URL.match(chunk):
            start += assignment.end()
            continue
        if chunk and chunk[0] in _LEADING:
            start += 1
            continue
        if chunk and chunk[-1] in _TRAILING:
            end -= 1
            continue
        return start, end


def _delimiter(line: str) -> str | None:
    if line.count("|") >= 2:
        return "|"
    if "\t" in line:
        return "\t"
    stripped = line.strip()
    if line.count(",") >= 2 or ("," in stripped and " " not in stripped):
        return ","
    return None


def _cells(start: int, line: str, delimiter: str | None) -> list[tuple[int, int]]:
    if delimiter != ",":
        return [(start, start + len(line))]
    spans, offset = [], start
    for cell in line.split(","):
        spans.append((offset, offset + len(cell)))
        offset += len(cell) + 1
    return spans


def find_possible_secrets(text: str) -> list[tuple[int, int, int]]:
    """Return ``(start, end, line_number)`` for each suspected secret."""
    # AEGIS's own tokens and markers are blanked (same length, so offsets hold):
    # they are neither credential words nor values.
    text = _MARKER.sub(lambda m: " " * len(m.group()), text)
    spans: list[tuple[int, int, int]] = []
    offset = 0
    previous_had_word = False
    table: str | None = None  # delimiter of a table whose header named a credential
    for number, raw in enumerate(text.splitlines(keepends=True), start=1):
        line = raw.rstrip("\r\n")
        has_word = has_credential_word(line)
        delimiter = _delimiter(line)
        if table is not None and delimiter != table:
            table = None
        if has_word or previous_had_word or table is not None:
            for cell_start, cell_end in _cells(offset, line, delimiter):
                for match in _CHUNK.finditer(text, cell_start, cell_end):
                    start, end = _trim(text, *match.span())
                    value = text[start:end]
                    if " " not in value:
                        if looks_secret(value):
                            spans.append((start, end, number))
                        continue
                    # A quoted sentence is one value only after a credential word
                    # and when it carries a digit or an unusual symbol.
                    named = previous_had_word or has_credential_word(line[: match.start() - offset])
                    if named and _PHRASE_MARK.search(value):
                        spans.append((start, end, number))
                        continue
                    for word in _WORD.finditer(text, start, end):
                        inner_start, inner_end = _trim(text, *word.span())
                        if looks_secret(text[inner_start:inner_end]):
                            spans.append((inner_start, inner_end, number))
        if has_word and delimiter is not None:
            table = delimiter
        # A blank line does not carry the word further.
        previous_had_word = has_word
        offset += len(raw)
    return spans
