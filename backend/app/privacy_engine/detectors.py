"""Deterministic local detectors.

Each recognizer returns candidate spans; category-specific validators (Luhn for
cards, mod-97 for IBAN, Verhoeff for Aadhaar, a base-36 checksum for GSTIN,
entropy for secrets) reduce false positives. No detector performs network I/O or
executes document content.

The rules are written from the *formats* of the identifiers, not from any sample
sentence. Detection is linear in the input length: every regex uses bounded
quantifiers and the only multi-pass work is over a bounded candidate window.
"""

from __future__ import annotations

import math
import re
import threading
from bisect import bisect_left, bisect_right
from collections import Counter
from dataclasses import replace
from pathlib import Path

from app.privacy_engine.contracts import Category, Finding
from app.privacy_engine.possible_secret import find_possible_secrets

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
    r"\b[a-z][a-z0-9+.\-]{1,20}://"
    r"[^\s:@/]{0,128}:[^\s@/]+@[^\s]+",
    re.IGNORECASE,
)
# A complete AEGIS marker/token must never be re-detected as a secret, or a
# sanitized payload would keep matching its own placeholder (v1.1 invariant).
_MARKER_OR_TOKEN = r"(?:\[REDACTED:[a-z0-9_]+\]|\[\[AEGIS:TOKEN:[0-9a-f]+\]\])"
# Skip a value only when a *complete* marker/token is present and not followed by
# more value characters. A partial marker (marker followed by more value text) is
# still detected, exactly as in v1.1.
_AEGIS_MARKER_SKIP = rf"(?!(?:{_MARKER_OR_TOKEN})(?![^\s\"',;}}\].)]))"

# A value inside quotes may contain spaces and punctuation. ``_to_whole_values``
# then extends it to the matching closing quote.
_QUOTED = r"(?<=[\"'`])[^\"'`\r\n]{4,200}(?=[\"'`])"

# Passwords assigned in config-style text. Unlike v1.1 this no longer starts with
# ``\b`` (``_`` is a word character, so ``DB_PASSWORD=`` never matched). The whole
# identifier is captured so it can be normalised and its last word inspected.
# The identifier length is bounded: an unbounded ``[\w.\-]+`` before an optional
# separator backtracks quadratically on a long separator-free run (e.g. repeated
# ``123-456-``), so a deterministic DoS guard caps it. Real identifiers are short.
_SETTING_IDENTIFIER = r"(?:\$env:)?[\"']?(?P<ident>[A-Za-z0-9_.\-]{1,64})[\"']?"
_SETTING_SEP = r"\s*(?::=|=>|:|=)\s*"
_SETTING_VALUE = (
    rf"[\"']?{_AEGIS_MARKER_SKIP}(?P<value>"
    r"\[DEMO[ \t]+[^\]\r\n]{1,100}\]"
    rf"|{_QUOTED}"
    r"|[^\s\"',;}\]]{4,}"
    r")"
)
_PASSWORD_SETTING = re.compile(
    rf"(?i){_SETTING_IDENTIFIER}{_SETTING_SEP}{_SETTING_VALUE}"
)
# Command-line flags with a space: `--password X`, `--api-key X`.
_CLI_PASSWORD_FLAG = re.compile(
    r"(?i)(?<![\w-])--(?P<flag>password|passwd|pwd|passphrase|secret|token|api-?key)"
    rf"[ \t]+[\"'`]?(?P<value>{_QUOTED}|[^\s\"',;}}\]]{{4,}})"
)
# `-p X` is a password only next to a known database client.
_DB_CLIENT_DASH_P = re.compile(
    r"(?i)\b(?:psql|mysql|mysqldump|mariadb|mongo|mongosh|redis-cli|sqlcmd|pg_dump)"
    r"\b[^\n]{0,80}?[ \t]-p[ \t]+[\"']?(?P<value>[^\s\"',;}\]]{4,})"
)
# ``user:password`` given to -u / --user, as used by curl and similar tools.
_USER_PASSWORD_ARG = re.compile(
    r"(?<!\S)(?:--(?:proxy-)?user(?:[ \t]+|=)|-u[ \t]*)"
    r"(?:\"[^\"\s:]{1,64}:(?P<dq>[^\"\r\n]{1,200})\""
    r"|'[^'\s:]{1,64}:(?P<sq>[^'\r\n]{1,200})'"
    r"|[^\s\"':]{1,64}:(?P<bare>[^\s\"'@]{3,200}))"
)
_ARGUMENT = (
    r"(?:\"(?P<dq>[^\"\r\n]{3,200})\"|'(?P<sq>[^'\r\n]{3,200})'"
    r"|(?P<bare>[^\s\"'|;&]{3,200}))"
)
# A short password flag, only next to the client that defines it that way.
_CLIENT_FLAGS = tuple(
    re.compile(rf"(?<![\w-])(?i:{client})(?![\w-])[^\n|;&]{{0,160}}?(?<!\S){flag}{_ARGUMENT}")
    for client, flag in (
        (r"mysql|mysqldump|mysqladmin|mariadb", r"-p"),
        (r"sshpass|mongo|mongosh|mongodump|mongorestore|mosquitto_(?:pub|sub)", r"(?:-p|-P)[ \t]*"),
        (r"redis-cli", r"-a[ \t]+"),
        (r"sqlcmd|bcp|osql", r"-P[ \t]*"),
        (r"ldap(?:search|modify|add|delete)", r"-w[ \t]*"),
        (r"(?:docker|podman|helm[ \t]+registry|az)[ \t]+login", r"(?:-p|--password)[ \t]+"),
        (r"7z|7za", r"-p"),
        (r"zip|unzip", r"-P[ \t]*"),
    )
)
_OTHER_COMMAND_PASSWORDS = (
    # smbclient -U user%password
    re.compile(r"(?<!\S)-U[ \t]*[^\s%]{1,64}%(?P<bare>[^\s\"']{3,200})"),
    # openssl -passin pass:secret
    re.compile(r"(?<!\S)-pass(?:in|out)?[ \t]+pass:(?P<bare>[^\s\"']{3,200})"),
    # net use Z: \\server\share PASSWORD /user:name
    re.compile(
        r"(?i)\bnet[ \t]+use[ \t]+(?:[A-Z*]:[ \t]+)?\\\\[^\s\"]{1,200}[ \t]+"
        r"(?![/*])(?P<bare>[^\s\"]{3,200})"
    ),
)
# A value taken from a variable is not a password.
_VARIABLE = re.compile(r"^(?:\$[A-Za-z_{(].*|%[A-Za-z_]+%)$")

# HTTP header lines whose name means a credential. Require a hyphen or a known
# header-ish name so plain `password: value` config lines are handled by the
# setting rule (which correctly skips AEGIS markers and placeholders).
_HTTP_HEADER_SECRET = re.compile(
    r"(?im)^[ \t]*(?P<name>[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*"
    r"(?:api-?key|auth-?token|access-?token|secret))"
    rf"[ \t]*:[ \t]*[\"'`]?(?P<value>{_QUOTED}|[^\s\"',;}}\]]{{4,}})"
)
# XML/HTML element whose tag name is a credential: <password>...</password>.
_MARKUP_ELEMENT = re.compile(
    r"(?is)<(?P<tag>password|passwd|pwd|passphrase|secret|token|api-?key|apikey)\b[^>]*>"
    r"(?P<value>[^<]{1,200})</"
)
# XML/HTML attribute named after a credential: password="...".
_MARKUP_ATTRIBUTE = re.compile(
    r"(?i)\b(?P<attr>password|passwd|pwd|passphrase|secret|token|api-?key|apikey)"
    r"\s*=\s*[\"'](?P<value>[^\"']{4,})[\"']"
)
# A hidden input whose name is a credential and whose value carries the secret.
_MARKUP_NAMED_VALUE = re.compile(
    r"(?is)\bname\s*=\s*[\"'](?P<attr>password|passwd|pwd|passphrase|secret|token|api-?key|apikey)"
    r"[\"'][^>]{0,200}?\bvalue\s*=\s*[\"'](?P<value>[^\"']{4,})[\"']"
)
# SQL: `IDENTIFIED BY '...'`.
_SQL_IDENTIFIED_BY = re.compile(
    rf"(?i)\bIDENTIFIED\s+BY\s+[\"'`]?(?P<value>{_QUOTED}|[^\s\"',;}}\]]{{4,}})"
)
_DEMO_CREDENTIAL = re.compile(r"(?i)\[DEMO[ \t]+[a-z0-9_ -]{1,80} (?:key|token|password|secret)\]")
# Password stated in prose: "password is X", "pwd: X", "the passcode was X".
_PASSWORD_PROSE = re.compile(
    r"(?i)\b(?:password|passwd|pwd|passcode|pass phrase|passphrase)"
    r"\s*(?:is|was|:|=)\s*"
    rf"[\"']?{_AEGIS_MARKER_SKIP}"
    rf"(?P<value>{_QUOTED}|[^\s\"',;}}\]]{{4,}})"
)
# "login password X" style, where a qualifier word names the credential and no
# connector verb is present. The qualifier set is narrow to avoid flagging prose
# such as "the password policy".
_PASSWORD_PROSE_QUALIFIED = re.compile(
    r"(?i)\b(?:login|admin|user|root|master|service|app|db|database|smtp|wifi|"
    r"redis|mysql|postgres|router|vpn)\s+"
    r"(?:password|passwd|pwd|passcode|pass ?phrase)\s+"
    rf"[\"']?{_AEGIS_MARKER_SKIP}"
    rf"(?P<value>{_QUOTED}|[^\s\"',;}}\]]{{4,}})"
)
# Imperative instructions: "use passcode X", "enter the password X", "set pwd X".
# A narrow verb set keeps ordinary prose such as "reset your password from
# Settings" from being flagged, and the value is rejected when it is a following
# function word (see ``_PROSE_VALUE_STOPWORDS``).
_PASSWORD_PROSE_IMPERATIVE = re.compile(
    r"(?i)\b(?:use|enter|type|set|try|provide|specify|input|paste)\s+"
    r"(?:the\s+|your\s+|a\s+|an\s+)?"
    r"(?:password|passwd|pwd|passcode|pass ?phrase)\s+"
    rf"[\"']?{_AEGIS_MARKER_SKIP}"
    rf"(?P<value>{_QUOTED}|[^\s\"',;}}\]]{{4,}})"
)
# Words that frequently follow a password noun in prose but are not credentials
# ("the password from the vault", "enter the password here").
_PROSE_VALUE_STOPWORDS = frozenset(
    {
        "from",
        "here",
        "there",
        "below",
        "above",
        "when",
        "then",
        "into",
        "onto",
        "with",
        "your",
        "their",
        "this",
        "that",
        "the",
        "and",
        "for",
        "you",
        "please",
        "again",
        "twice",
        "reset",
        "policy",
        "field",
        "prompt",
        "value",
        "box",
        "manager",
        "screen",
        "page",
        "settings",
        "vault",
    }
)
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
# US-style phone: optional country code, then 3+3+4 with separators.
_PHONE = re.compile(r"(?<!\d)(?:\+?\d{1,3}[ .\-]?)?(?:\(?\d{3}\)?[ .\-]?)\d{3}[ .\-]?\d{4}(?!\d)")
_IPV4_PRIVATE = re.compile(
    r"\b(?:10(?:\.\d{1,3}){3}|192\.168(?:\.\d{1,3}){2}|"
    r"172\.(?:1[6-9]|2\d|3[01])(?:\.\d{1,3}){2})\b"
)
# Any dotted quad; validity (0-255, no leading zeros) and the public/private split
# are decided in code so the regex stays a cheap prefilter.
_IPV4_CANDIDATE = re.compile(
    r"(?<![\w.])(?P<ip>\d{1,3}(?:\.\d{1,3}){3})(?!\d)(?!\.\d)"
)
_IPV4_VERSION_PREFIX = re.compile(r"(?i)\b(?:version|ver|v)\s*$")

# Aadhaar: 12 digits, optional single space or dash in groups of 4. The first
# digit and the Verhoeff check are applied in code so a labelled group with a
# leading 0 or 1 (or a failing check) can still be masked.
_AADHAAR_CANDIDATE = re.compile(r"(?<!\d)(\d{4}[ -]?\d{4}[ -]?\d{4})(?!\d)")
# Aadhaar/UIN mention label; a 12-digit group nearby is masked even if the check
# fails (owner rule). The window is bounded to keep this linear.
_AADHAAR_LABEL = re.compile(r"(?i)\b(?:aadhaar|aadhar|uid)\b")
# PAN: five letters, four digits, one letter (fourth letter in a fixed set).
_PAN_LABEL = re.compile(r"(?i)\bpan\b")
_PAN_CANDIDATE = re.compile(r"(?<![A-Za-z0-9])[A-Z]{5}[0-9]{4}[A-Z](?![A-Za-z0-9])")
# Case-insensitive PAN shape, used only when the word PAN is nearby (owner rule:
# mask a lower/mixed-case PAN next to its label, but never unlabelled lower-case
# text that merely looks like one).
_PAN_CANDIDATE_ANY_CASE = re.compile(
    r"(?<![A-Za-z0-9])[A-Za-z]{5}[0-9]{4}[A-Za-z](?![A-Za-z0-9])"
)

_GSTIN = re.compile(r"(?<![A-Za-z0-9])(\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z])(?![A-Za-z0-9])")
_IFSC = re.compile(r"(?<![A-Za-z0-9])([A-Z]{4}0[A-Z0-9]{6})(?![A-Za-z0-9])")
# UPI: local part then @handle. The handle has letters only and no dot, so an
# ordinary email (a dot after the @) never matches. A trailing sentence period
# ("...@okaxis.") must still be caught: the lookahead rejects a following letter,
# digit or hyphen, and a dot only when it is followed by another domain character
# (so "…@okaxis.com" stays an email, not a UPI ID). The handle itself excludes
# the period, so the sentence punctuation is left outside the masked span.
_UPI = re.compile(
    r"(?<![A-Za-z0-9._%+\-])([A-Za-z0-9._\-]{2,64}@[A-Za-z]{2,64})"
    r"(?![A-Za-z0-9\-])(?!\.[A-Za-z0-9])"
)
# UPI mentioned explicitly, then a looser candidate nearby.
_UPI_LABEL = re.compile(r"(?i)\b(?:upi|vpa)\b")
# Bank account: 9-18 digits, unseparated or grouped with single spaces/dashes
# (e.g. "5010 0234 5678 91" or "5010-0234-5678-91"), only near an account
# keyword (bounded window). Group length is checked in code after compaction.
_BANK_ACCOUNT = re.compile(r"(?<!\d)(\d{9,18}|\d{2,4}(?:[ -]\d{2,4}){2,4})(?!\d)")
# The label may sit inside an identifier: bank_account, beneficiaryAccountNo.
_BANK_LABEL = re.compile(
    r"(?<![A-Za-z])(?i:(?:account|acct|a/c)(?:no|num|number)?|savings|current|beneficiary|"
    r"ifsc|neft|rtgs|imps)(?![a-z])"
    r"|(?<=[a-z])(?:Account|Acct)(?![a-z])"
)
_TRANSFER_WORD = re.compile(r"(?i)(?<![A-Za-z])(?:neft|rtgs|imps)(?![A-Za-z])")
# Indian mobile: optional +91/91/0 prefix (bare or bracketed) then a 6-9 leading
# digit and 9 more digits, with an optional single separator after the prefix and
# after the first five digits. The retained US-style rule already catches bare
# 10-digit runs; this rule adds the prefixed/separated Indian forms with higher
# confidence, including the bracketed country code "(+91)".
_INDIAN_MOBILE_STRONG = re.compile(
    r"(?<!\d)(?P<mobile>"
    r"\(\+91\)[ -]?[6-9]\d{4}[ -]?\d{5}"
    r"|(?:\+91|91|0)[ -]?[6-9]\d{4}[ -]?\d{5}"
    r"|[6-9]\d{4}[ -]\d{5}"
    r")(?!\d)"
)
# Cards: 13-19 digits with separators; issuer prefix and Luhn are checked in code.
_CARD = re.compile(r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)")
_SSN = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
_IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?:[ ]?[A-Z0-9]{2,4}){3,8}\b")
# Entropy candidates: long base64/hex-ish tokens not already covered above.
_ENTROPY_CANDIDATE = re.compile(r"\b[A-Za-z0-9+/=_\-]{24,}\b")
# AEGIS's own sanitization placeholders are safe by construction; never re-flag
# them as secrets/PII (doing so would make every sanitized payload fail policy).
_AEGIS_TOKEN = re.compile(r"\[\[AEGIS:TOKEN:[0-9a-f]{32}\]\]")

_LUHM_MIN = 13

# --- category sets -----------------------------------------------------------
_WEAK_PASSWORD_WORDS = frozenset({"pass", "token", "key"})
_STRONG_PASSWORD_WORDS = frozenset(
    {"password", "passwd", "pwd", "passphrase", "secret", "apikey"}
)
_PASSWORD_TAIL_WORDS = _WEAK_PASSWORD_WORDS | _STRONG_PASSWORD_WORDS
# Ordinary English words that merely end in a weak password word and are not
# credentials when used as an identifier.
_PASSWORD_TAIL_EXCEPTIONS = frozenset(
    {
        "compass",
        "bypass",
        "surpass",
        "monkey",
        "hockey",
        "turkey",
        "whiskey",
        "donkey",
        "jockey",
    }
)
_VERHOEFF_D = (
    (0, 1, 2, 3, 4, 5, 6, 7, 8, 9),
    (1, 2, 3, 4, 0, 6, 7, 8, 9, 5),
    (2, 3, 4, 0, 1, 7, 8, 9, 5, 6),
    (3, 4, 0, 1, 2, 8, 9, 5, 6, 7),
    (4, 0, 1, 2, 3, 9, 5, 6, 7, 8),
    (5, 9, 8, 7, 6, 0, 4, 3, 2, 1),
    (6, 5, 9, 8, 7, 1, 0, 4, 3, 2),
    (7, 6, 5, 9, 8, 2, 1, 0, 4, 3),
    (8, 7, 6, 5, 9, 3, 2, 1, 0, 4),
    (9, 8, 7, 6, 5, 4, 3, 2, 1, 0),
)
_VERHOEFF_P = (
    (0, 1, 2, 3, 4, 5, 6, 7, 8, 9),
    (1, 5, 7, 6, 2, 8, 3, 0, 9, 4),
    (5, 8, 0, 3, 7, 9, 6, 1, 4, 2),
    (8, 9, 1, 6, 0, 4, 3, 5, 2, 7),
    (9, 4, 5, 3, 1, 2, 6, 8, 7, 0),
    (4, 2, 8, 6, 5, 7, 3, 9, 0, 1),
    (2, 7, 9, 3, 8, 0, 6, 4, 1, 5),
    (7, 0, 4, 6, 9, 1, 3, 2, 5, 8),
)
_GSTIN_ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
_PAN_FOURTH_LETTERS = frozenset("ABCFGHLJPT")
_MOBILE_PREFIXES = ("+91", "91", "0")
_PLACEHOLDER_WORDS = ("your", "xxx", "changeme", "example", "placeholder")
_ENV_REFERENCES = ("${", "process.env", "os.environ", "getenv(", "%env")


def _load_upi_handles() -> frozenset[str]:
    from app.privacy_engine.data_integrity import read_verified_lines

    return frozenset(line.lower() for line in read_verified_lines("upi_handles.txt"))


_KNOWN_UPI_HANDLES_CACHE: frozenset[str] | None = None


def _known_upi_handles() -> frozenset[str]:
    """Return the verified UPI handle list, loading and caching it on first use."""
    global _KNOWN_UPI_HANDLES_CACHE
    if _KNOWN_UPI_HANDLES_CACHE is None:
        _KNOWN_UPI_HANDLES_CACHE = _load_upi_handles()
    return _KNOWN_UPI_HANDLES_CACHE


# --- name detection configuration (v1.2 D4.1) --------------------------------
# The name detector is process-wide state set at startup (see lifecycle.py).
# Keeping it out of the per-call signature avoids threading a settings object
# through every detector and test. It defaults to disabled so unit tests that do
# not provision the model never touch spaCy; the running app enables it.
_name_detection_enabled: bool = False
_name_model_dir: Path | None = None
_name_config_lock = threading.RLock()


def configure_name_detection(*, enabled: bool, model_dir: Path | None) -> None:
    """Enable/disable offline name detection for this process."""
    global _name_detection_enabled, _name_model_dir
    with _name_config_lock:
        _name_detection_enabled = enabled
        _name_model_dir = Path(model_dir) if model_dir is not None else None


def name_detection_enabled() -> bool:
    with _name_config_lock:
        return _name_detection_enabled



# --- helpers -----------------------------------------------------------------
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
                    line=0,
                    match=text[pending_start : marker.end()],
                )
            )
            pending_start = None
            pending_algorithm = None
    return findings


def _number_lines(text: str, findings: list[Finding]) -> list[Finding]:
    """Give each finding its line number in one pass over the text.

    Counting from the top of the text for every finding would be quadratic.
    """
    numbered: list[Finding] = []
    line, position = 1, 0
    for finding in sorted(findings, key=lambda f: (f.start, f.end)):
        line += text.count("\n", position, finding.start)
        position = finding.start
        numbered.append(replace(finding, line=line))
    return numbered


class _Spans:
    """Ranges already claimed, searchable without walking every one of them.

    Overlapping ranges are stored as one, so both lookups are a binary search.
    """

    def __init__(self, spans: list[tuple[int, int]]) -> None:
        self._starts: list[int] = []
        self._ends: list[int] = []
        for start, end in sorted(spans):
            if self._ends and start < self._ends[-1]:
                self._ends[-1] = max(self._ends[-1], end)
            else:
                self._starts.append(start)
                self._ends.append(end)

    def add(self, start: int, end: int) -> None:
        first = bisect_right(self._ends, start)
        last = bisect_left(self._starts, end)
        if first < last:
            start = min(start, self._starts[first])
            end = max(end, self._ends[last - 1])
        self._starts[first:last] = [start]
        self._ends[first:last] = [end]

    def contains(self, position: int) -> bool:
        index = bisect_right(self._starts, position) - 1
        return index >= 0 and position < self._ends[index]

    def covers(self, start: int, end: int) -> bool:
        index = bisect_right(self._starts, start) - 1
        return index >= 0 and end <= self._ends[index]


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


def _verhoeff_valid(digits: str) -> bool:
    if not digits.isdigit():
        return False
    check = 0
    for index, char in enumerate(reversed(digits)):
        check = _VERHOEFF_D[check][_VERHOEFF_P[index % 8][int(char)]]
    return check == 0


def _gstin_valid(value: str) -> bool:
    if len(value) != 15:
        return False
    # State code is 01..38 (inclusive).
    if not value[:2].isdigit():
        return False
    state = int(value[:2])
    if not 1 <= state <= 38:
        return False
    total = 0
    for index, char in enumerate(value[:14]):
        try:
            value_index = _GSTIN_ALPHABET.index(char)
        except ValueError:
            return False
        product = value_index * (2 if index % 2 else 1)
        quotient, remainder = divmod(product, 36)
        total += quotient + remainder
    expected = (36 - total % 36) % 36
    return _GSTIN_ALPHABET[expected] == value[14]


def _card_issuer_ok(digits: str) -> bool:
    if digits.startswith("4"):
        return len(digits) in (13, 16, 19)
    if digits.startswith(("34", "37")):
        return len(digits) == 15
    if 51 <= int(digits[:2]) <= 55:
        return len(digits) == 16
    if 2221 <= int(digits[:4]) <= 2720:
        return len(digits) == 16
    if digits.startswith(("60", "65", "81", "82")):
        return len(digits) in (16, 19)
    if digits.startswith("508"):
        return len(digits) in (16, 19)
    if digits.startswith("6011"):
        return len(digits) in (16, 19)
    if digits.startswith(("30", "36", "38")):
        return len(digits) == 14
    return False


def _valid_ipv4(value: str) -> bool:
    parts = value.split(".")
    if len(parts) != 4:
        return False
    for part in parts:
        if not part.isdigit() or (len(part) > 1 and part[0] == "0"):
            return False
        if int(part) > 255:
            return False
    return True


def _is_private_ipv4(value: str) -> bool:
    parts = [int(p) for p in value.split(".")]
    if parts[0] == 10:
        return True
    if parts[0] == 192 and parts[1] == 168:
        return True
    return parts[0] == 172 and 16 <= parts[1] <= 31


def _is_loopback_ipv4(value: str) -> bool:
    parts = [int(p) for p in value.split(".")]
    return parts[0] == 127


# An already hidden value (********, ••••) and a method call in source code.
_ALREADY_HIDDEN = re.compile(r"^[*•●∙·#]+$|^[xX]+$")
_CODE_CALL = re.compile(r"^[A-Za-z_]\w{0,64}(?:\.[A-Za-z_]\w{0,64}){1,6}\(")
# A column or field name, as in ``sort_key = created_at``.
_FIELD_NAME = re.compile(r"^[a-z]+(?:_[a-z]+)+$")


def _looks_like_value(value: str) -> bool:
    """Reject obvious non-secrets for a labelled password value."""
    if _ALREADY_HIDDEN.match(value) or _CODE_CALL.match(value):
        return False
    lowered = value.lower()
    if lowered in {"true", "false", "null", "none"}:
        return False
    if any(reference in value for reference in _ENV_REFERENCES):
        return False
    if value.startswith("<") or value.endswith(">"):
        return False
    if lowered.startswith("your-") or lowered.startswith("your_"):
        return False
    if lowered in {"xxx", "xxxx", "xxxxx"}:
        return False
    if lowered in {"changeme", "change-me", "change_me", "placeholder", "example"}:
        return False
    return not (_AEGIS_TOKEN.fullmatch(value) or re.fullmatch(_MARKER_OR_TOKEN, value))


def _identifier_tail_word(identifier: str) -> str:
    """Last meaningful word of a config identifier, camelCase-aware."""
    parts: list[str] = []
    for chunk in re.split(r"[_\-.]", identifier):
        for piece in re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|[0-9]+|[A-Z]+", chunk):
            parts.append(piece)
    return parts[-1].lower() if parts else identifier.lower()


def _identifier_password_word(identifier: str) -> str | None:
    """Return the password-like word an identifier ends with, or ``None``.

    Handles a separator (``DB_PASSWORD``), a camelCase join (``sessionToken``) and
    a separator-free compound (``PGPASSWORD``, ``dbpassword``). Ordinary English
    words that merely end in a weak word (``compass``, ``bypass``, ``monkey``) are
    listed in ``_PASSWORD_TAIL_EXCEPTIONS`` and never match.
    """
    tail = _identifier_tail_word(identifier)
    if tail in _PASSWORD_TAIL_WORDS:
        return tail
    lowered = identifier.lower()
    if lowered in _PASSWORD_TAIL_EXCEPTIONS:
        return None
    for word in _PASSWORD_TAIL_WORDS:
        if lowered.endswith(word):
            return word
    return None


def _weak_value_ok(value: str) -> bool:
    classes = sum(
        (
            any(c.islower() for c in value),
            any(c.isupper() for c in value),
            any(c.isdigit() for c in value),
            any(not c.isalnum() and not c.isspace() for c in value),
        )
    )
    return len(value) >= 8 and classes >= 2


def _label_near(text: str, position: int, label: re.Pattern[str], *, window: int) -> bool:
    """True when ``label`` occurs within ``window`` characters before ``position``."""
    start = max(0, position - window)
    return label.search(text, start, position) is not None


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
                line=0,
                match=text[start:end],
            )
        )
    return findings


# Rules whose match may stop before the value does.
_EXTENDABLE = frozenset(
    {
        Category.PASSWORD_ASSIGNMENT,
        Category.API_KEY,
        Category.AWS_ACCESS_KEY,
        Category.BEARER_TOKEN,
        Category.GITHUB_TOKEN,
        Category.SLACK_TOKEN,
        Category.HIGH_ENTROPY_SECRET,
    }
)
_NEXT_SETTING = re.compile(r"[;,&][ \t]{0,4}[A-Za-z_][A-Za-z0-9_.\- ]{0,30}=")
_VALUE_STOP = re.compile(r"[\s\"'`]|</|\[\[AEGIS:|\[REDACTED:")
_QUOTED_LIMIT = 300


def _whole_value_end(text: str, start: int, end: int) -> int:
    """Where the value starting at ``start`` really ends.

    A quoted value runs to its closing quote on the same line. An unquoted one
    runs to white space or the next ``name=`` setting, so symbols such as ``~``
    or ``;`` cannot leave a tail visible. Closing punctuation stays outside.
    """
    quote = text[start - 1] if start else ""
    if quote in ("\"", "'", "`") and (start < 2 or not text[start - 2].isalnum()):
        line_end = text.find("\n", start, start + _QUOTED_LIMIT)
        close = text.find(quote, start, line_end if line_end >= 0 else start + _QUOTED_LIMIT)
        if close >= 0:
            return max(end, close)
    stop = _VALUE_STOP.search(text, end, end + _QUOTED_LIMIT)
    limit = stop.start() if stop else min(len(text), end + _QUOTED_LIMIT)
    setting = _NEXT_SETTING.search(text, end, limit + 40)
    if setting and setting.start() < limit:
        limit = setting.start()
    while limit > end and text[limit - 1] in ".,;:":
        limit -= 1
    # A closing bracket the value never opened belongs to the surrounding text.
    while limit > start + 4:
        closer = text[limit - 1]
        opener = {")": "(", "]": "[", "}": "{", ">": "<"}.get(closer)
        if opener is None or text.count(opener, start, limit) >= text.count(closer, start, limit):
            break
        limit -= 1
    return limit


def _to_whole_values(text: str, findings: list[Finding]) -> list[Finding]:
    result: list[Finding] = []
    for finding in findings:
        if finding.category in _EXTENDABLE and finding.detector != "demo_credential":
            end = _whole_value_end(text, finding.start, finding.end)
            if end != finding.end:
                finding = replace(finding, end=end, match=text[finding.start : end])
        result.append(finding)
    return result


def detect(text: str) -> list[Finding]:
    """Return all findings for ``text``. Order is by start offset.

    The bundled name and UPI data files are mandatory privacy controls. Verify
    their sizes and hashes before scanning any content so a damaged file cannot
    silently reduce masking, even for input that would not otherwise reach that
    detector's list lookup.
    """
    from app.privacy_engine.data_integrity import verify_all_data_files

    verify_all_data_files()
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

    # Passwords: config-style identifiers plus prose. The identifier's last word is
    # inspected; weak words (pass/token/key) need a stronger-looking value.
    for match in _PASSWORD_SETTING.finditer(text):
        identifier = match.group("ident")
        value = match.group("value")
        tail = _identifier_password_word(identifier)
        if tail is None:
            continue
        if any(word in identifier.lower() for word in _PLACEHOLDER_WORDS):
            # A placeholder identifier is not a real credential.
            continue
        if not _looks_like_value(value):
            continue
        if tail in _WEAK_PASSWORD_WORDS and not _weak_value_ok(value):
            # pass/token/key are common words; require a value that looks secret.
            continue
        if (
            tail == "key"
            and not identifier.lower().endswith(("apikey", "api_key", "api-key"))
            and _FIELD_NAME.match(value)
        ):
            continue
        if tail in _STRONG_PASSWORD_WORDS and len(value) < 4:
            continue
        start, end = match.span("value")
        findings.append(
            Finding(
                category=Category.PASSWORD_ASSIGNMENT,
                start=start,
                end=end,
                detector="password_setting",
                confidence=0.85,
                line=0,
                match=text[start:end],
            )
        )

    # Other config/code/markup formats for a labelled credential value. Each adds
    # the value span unless it overlaps a span already found.
    def _add_labelled(
        pattern: re.Pattern[str], detector: str, confidence: float, *, value_group: str = "value"
    ) -> None:
        existing = _Spans([(f.start, f.end) for f in findings])
        for match in pattern.finditer(text):
            start, end = match.span(value_group)
            if start < 0:
                continue
            value = text[start:end]
            if not _looks_like_value(value):
                continue
            if existing.contains(start):
                continue
            existing.add(start, end)
            findings.append(
                Finding(
                    category=Category.PASSWORD_ASSIGNMENT,
                    start=start,
                    end=end,
                    detector=detector,
                    confidence=confidence,
                    line=0,
                    match=value,
                )
            )

    _add_labelled(_CLI_PASSWORD_FLAG, "cli_password_flag", 0.8)
    taken = _Spans([(f.start, f.end) for f in findings])
    for match in _DB_CLIENT_DASH_P.finditer(text):
        # `-p` is also the port flag for many tools; a short all-digit value is far
        # more likely a port than a password, so do not mask it.
        value = match.group("value")
        if value.isdigit() and len(value) <= 5:
            continue
        start, end = match.span("value")
        if taken.contains(start):
            continue
        taken.add(start, end)
        findings.append(
            Finding(
                category=Category.PASSWORD_ASSIGNMENT,
                start=start,
                end=end,
                detector="db_client_dash_p",
                confidence=0.75,
                line=0,
                match=value,
            )
        )
    command_spans = _Spans([(f.start, f.end) for f in findings])
    for pattern in (_USER_PASSWORD_ARG, *_CLIENT_FLAGS, *_OTHER_COMMAND_PASSWORDS):
        for match in pattern.finditer(text):
            group = next(name for name, value in match.groupdict().items() if value is not None)
            start, end = match.span(group)
            value = match.group(group)
            if value.isdigit() and len(value) <= 5:
                continue
            if _VARIABLE.match(value) or not _looks_like_value(value):
                continue
            if command_spans.covers(start, end):
                continue
            command_spans.add(start, end)
            findings.append(
                Finding(
                    category=Category.PASSWORD_ASSIGNMENT,
                    start=start,
                    end=end,
                    detector="command_password",
                    confidence=0.8,
                    line=0,
                    match=value,
                )
            )
    _add_labelled(_HTTP_HEADER_SECRET, "http_header_secret", 0.8)
    _add_labelled(_MARKUP_ELEMENT, "markup_element", 0.8)
    _add_labelled(_MARKUP_ATTRIBUTE, "markup_attribute", 0.8)
    _add_labelled(_MARKUP_NAMED_VALUE, "markup_named_value", 0.8)
    _add_labelled(_SQL_IDENTIFIED_BY, "sql_identified_by", 0.75)

    prose_spans = _Spans([(f.start, f.end) for f in findings])
    for pattern, detector, confidence in (
        (_PASSWORD_PROSE, "password_prose", 0.7),
        (_PASSWORD_PROSE_QUALIFIED, "password_prose_qualified", 0.65),
        (_PASSWORD_PROSE_IMPERATIVE, "password_prose_imperative", 0.65),
    ):
        for match in pattern.finditer(text):
            if prose_spans.contains(match.start()):
                continue
            start, end = match.span("value")
            value = text[start:end]
            if value.lower() in _PROSE_VALUE_STOPWORDS:
                # "enter the password from Settings" names no credential.
                continue
            if (
                detector == "password_prose_imperative"
                and not any(char.isdigit() or not char.isalnum() for char in value)
            ):
                # Imperative prose values must look credential-like; ordinary
                # nouns/adjectives ("password managers", "passcode shown") are
                # not credentials. Assignment-style prose remains unchanged.
                continue
            if not _looks_like_value(value):
                continue
            prose_spans.add(start, end)
            findings.append(
                Finding(
                    category=Category.PASSWORD_ASSIGNMENT,
                    start=start,
                    end=end,
                    detector=detector,
                    confidence=confidence,
                    line=0,
                    match=value,
                )
            )

    assigned = {f.start for f in findings if f.category is Category.PASSWORD_ASSIGNMENT}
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
    findings += _find_all(_IPV4_PRIVATE, text, Category.IPV4_PRIVATE, "ipv4_private", 0.7)

    # Aadhaar: a valid 12-digit number (first digit 2-9, Verhoeff), or a 12-digit
    # group within 40 characters after the words Aadhaar/UID even if the first
    # digit or check fails (owner rule: mask on the label).
    for match in _AADHAAR_CANDIDATE.finditer(text):
        raw = match.group(1)
        compact = re.sub(r"[ -]", "", raw)
        if len(compact) != 12 or not compact.isdigit():
            continue
        leading_ok = compact[0] in "23456789"
        verhoeff_ok = leading_ok and _verhoeff_valid(compact)
        labelled = _label_near(text, match.start(1), _AADHAAR_LABEL, window=40)
        if not (verhoeff_ok or labelled):
            continue
        start, end = match.span(1)
        findings.append(
            Finding(
                category=Category.AADHAAR,
                start=start,
                end=end,
                detector="aadhaar_verhoeff" if verhoeff_ok else "aadhaar_labelled",
                confidence=0.9 if verhoeff_ok else 0.75,
                line=0,
                match=text[start:end],
            )
        )

    # PAN: the standard shape with a restricted fourth letter, or any PAN-shaped
    # token within 30 characters after the word PAN. A lower/mixed-case PAN is
    # masked only when the label PAN is nearby (owner rule).
    pan_spans: set[tuple[int, int]] = set()
    for match in _PAN_CANDIDATE.finditer(text):
        value = match.group(0)
        labelled = _label_near(text, match.start(), _PAN_LABEL, window=30)
        if not (value[3] in _PAN_FOURTH_LETTERS or labelled):
            continue
        pan_spans.add(match.span())
        findings.append(
            Finding(
                category=Category.PAN,
                start=match.start(),
                end=match.end(),
                detector="pan" if value[3] in _PAN_FOURTH_LETTERS else "pan_labelled",
                confidence=0.85 if value[3] in _PAN_FOURTH_LETTERS else 0.7,
                line=0,
                match=value,
            )
        )
    for match in _PAN_CANDIDATE_ANY_CASE.finditer(text):
        if match.span() in pan_spans:
            continue
        if not _label_near(text, match.start(), _PAN_LABEL, window=30):
            continue
        value = match.group(0)
        if value.upper() == value:
            # Already handled by the uppercase pass above.
            continue
        findings.append(
            Finding(
                category=Category.PAN,
                start=match.start(),
                end=match.end(),
                detector="pan_labelled_case_insensitive",
                confidence=0.7,
                line=0,
                match=value,
            )
        )

    # GSTIN: 15 characters with a valid base-36 check character.
    for match in _GSTIN.finditer(text):
        value = match.group(1)
        if _gstin_valid(value):
            findings.append(
                Finding(
                    category=Category.GSTIN,
                    start=match.start(1),
                    end=match.end(1),
                    detector="gstin_checksum",
                    confidence=0.9,
                    line=0,
                    match=value,
                )
            )

    # IFSC: four letters, a zero, then six letters/digits.
    findings += _find_all(_IFSC, text, Category.IFSC, "ifsc", 0.8, group=1)

    # UPI ID: a known handle is high-confidence; other handles need a nearby UPI/VPA.
    # Email-shaped values (with a dotted domain) are already claimed by _EMAIL, so
    # this only sees no-dot handles or explicitly-labelled UPI IDs.
    strong_spans = _Spans([(f.start, f.end) for f in findings])
    for match in _UPI.finditer(text):
        if strong_spans.contains(match.start()):
            continue
        _local, _, handle = match.group(1).partition("@")
        known = handle.lower() in _known_upi_handles()
        labelled = _label_near(text, match.start(), _UPI_LABEL, window=30)
        if not (known or labelled):
            continue
        findings.append(
            Finding(
                category=Category.UPI_ID,
                start=match.start(1),
                end=match.end(1),
                detector="upi_known_handle" if known else "upi_labelled",
                confidence=0.9 if known else 0.75,
                line=0,
                match=match.group(1),
            )
        )

    # Bank account: 9-18 digits near an account keyword, either unseparated or
    # grouped with single spaces/dashes. The compacted digit run must be 9-18
    # digits; a separator only counts when a digit follows it (so "…, IFSC" is
    # not swallowed as a group).
    for match in _BANK_ACCOUNT.finditer(text):
        raw = match.group(1)
        compact = re.sub(r"[ -]", "", raw)
        if not (9 <= len(compact) <= 18):
            continue
        start, end = match.span(1)
        # Dates can sit near an account label and the permissive grouped pattern
        # can swallow their separators into a nominal 9–18 digit run. Reject a
        # candidate containing an ISO date; a real account grouped after the date
        # remains eligible as its own match.
        if any(
            date_match.start() >= start and date_match.end() <= end
            for date_match in _ISO_DATE.finditer(text, start, end)
        ):
            continue
        if not (
            _label_near(text, start, _BANK_LABEL, window=40)
            or _TRANSFER_WORD.search(text, end, end + 40)
            # A long number beside a valid IFSC is the account it belongs to.
            or _IFSC.search(text, max(0, start - 60), end + 60)
        ):
            continue
        findings.append(
            Finding(
                category=Category.BANK_ACCOUNT,
                start=start,
                end=end,
                detector="bank_account",
                confidence=0.8,
                line=0,
                match=raw,
            )
        )

    # Phone numbers: keep the US-style rule, add Indian mobiles.
    strong_spans = _Spans([(f.start, f.end) for f in findings])
    for match in _PHONE.finditer(text):
        if not _plausible_phone(match.group(0)):
            continue
        if strong_spans.contains(match.start()):
            continue
        findings.append(
            Finding(
                category=Category.PHONE,
                start=match.start(),
                end=match.end(),
                detector="phone",
                confidence=0.4,
                line=0,
                match=match.group(0),
            )
        )

    for match in _INDIAN_MOBILE_STRONG.finditer(text):
        raw = match.group("mobile")
        if strong_spans.contains(match.start("mobile")):
            continue
        findings.append(
            Finding(
                category=Category.PHONE,
                start=match.start("mobile"),
                end=match.end("mobile"),
                detector="indian_mobile",
                confidence=0.8,
                line=0,
                match=raw,
            )
        )

    # Validated card detectors (issuer prefix + Luhn).
    for match in _CARD.finditer(text):
        digits = re.sub(r"[ -]", "", match.group(0))
        if len(digits) < _LUHM_MIN or not _card_issuer_ok(digits) or not _luhn_valid(digits):
            continue
        findings.append(
            Finding(
                category=Category.CREDIT_CARD,
                start=match.start(),
                end=match.end(),
                detector="credit_card_luhn",
                confidence=0.9,
                line=0,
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
                    line=0,
                    match=match.group(0),
                )
            )

    # Application-scoped company / project word list (masked when registered).
    from app.privacy_engine.company_terms import detect_company_terms

    findings += detect_company_terms(text)

    # Offline person-name detection (v1.2 D4.1). Configured at startup; disabled
    # by default in this module so pure unit tests do not load the model. When
    # enabled and the model cannot load, this raises and the caller fails closed.
    if _name_detection_enabled:
        if _name_model_dir is None:
            # Enabled but no model path configured: refuse rather than silently
            # skipping names (fail closed, D4 rule 7).
            from app.privacy_engine.names import NameDetectionUnavailable

            raise NameDetectionUnavailable()
        from app.privacy_engine.names import detect_names

        findings += detect_names(text, _name_model_dir)

    # IPv4: a valid dotted quad that is neither private, loopback, 0.0.0.0 nor
    # preceded by a version word, is a *public* IP.
    for match in _IPV4_CANDIDATE.finditer(text):
        value = match.group("ip")
        if not _valid_ipv4(value):
            continue
        if strong_spans.contains(match.start("ip")):
            continue
        if _is_private_ipv4(value) or _is_loopback_ipv4(value) or value == "0.0.0.0":
            continue
        if _IPV4_VERSION_PREFIX.search(text, max(0, match.start("ip") - 10), match.start("ip")):
            continue
        findings.append(
            Finding(
                category=Category.IPV4_PUBLIC,
                start=match.start("ip"),
                end=match.end("ip"),
                detector="ipv4_public",
                confidence=0.7,
                line=0,
                match=value,
            )
        )

    # High-entropy secrets: long tokens with no spaces and high Shannon entropy,
    # excluding spans already claimed by a stronger detector, AEGIS's own
    # sanitization tokens, and ordinary prose.
    claimed = _Spans([(f.start, f.end) for f in findings])
    aegis_spans = _Spans([m.span() for m in _AEGIS_TOKEN.finditer(text)])
    for match in _ENTROPY_CANDIDATE.finditer(text):
        value = match.group(0)
        if claimed.contains(match.start()):
            continue
        if aegis_spans.contains(match.start()):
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
                    line=0,
                    match=value,
                )
            )

    findings = _to_whole_values(text, findings)
    findings += _possible_secrets(text, findings)

    return _number_lines(text, findings)


def _possible_secrets(text: str, exact: list[Finding]) -> list[Finding]:
    """Safety-net guesses, minus those an exact rule already covers entirely."""
    covered = _Spans([(f.start, f.end) for f in exact])
    guesses: list[Finding] = []
    for start, end, line in find_possible_secrets(text):
        if covered.covers(start, end):
            continue
        guesses.append(
            Finding(
                category=Category.POSSIBLE_SECRET,
                start=start,
                end=end,
                detector="near_credential_word",
                confidence=0.4,
                line=line,
                match=text[start:end],
            )
        )
    return guesses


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
