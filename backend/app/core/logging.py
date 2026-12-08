"""Logging setup with mandatory secret redaction.

Every log record passes through :class:`SecretRedactingFilter`. The filter is
deliberately conservative: it strips values that look like credentials even if
a caller mistakenly logs a full request payload. This is defence in depth, not
a licence to log sensitive data.
"""

from __future__ import annotations

import json
import logging
import re
import sys
from collections.abc import Iterable
from datetime import UTC, datetime

REDACTED = "[REDACTED]"

# Ordered patterns: (name, regex). Patterns run on both the message and its
# formatted arguments. Keep these anchored enough to avoid redacting normal prose.
_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "private_key",
        re.compile(
            r"-----BEGIN (?:RSA |EC |OPENSSH |DSA |PGP )?PRIVATE KEY-----.*?"
            r"-----END (?:RSA |EC |OPENSSH |DSA |PGP )?PRIVATE KEY-----",
            re.DOTALL,
        ),
    ),
    (
        "bearer_token",
        re.compile(r"\bBearer\s+[A-Za-z0-9._\-+/=]{16,}", re.IGNORECASE),
    ),
    (
        "api_key",
        re.compile(
            r"\b(?:sk|pk|rk|api|key|token)[-_]?(?:live|test|proj)?[-_]?[A-Za-z0-9]{20,}\b",
            re.IGNORECASE,
        ),
    ),
    (
        "aws_access_key",
        re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    ),
    (
        "github_token",
        re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}\b"),
    ),
    (
        "jwt",
        re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b"),
    ),
    (
        "slack_token",
        re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}\b"),
    ),
    (
        "connection_string",
        re.compile(
            r"\b(?:postgres(?:ql)?|mysql|mongodb(?:\+srv)?|redis|mssql)://"
            r"[^\s:@/]+:[^\s@/]+@[^\s]+",
            re.IGNORECASE,
        ),
    ),
    (
        "password_assignment",
        re.compile(
            r"(?i)\b[\"']?(?:password|passwd|pwd|secret|api[_\- ]?key|access[_\- ]?token)"
            r"[\"']?\s*[:=]\s*[\"']?([^\s\"',;}\]]{4,})[\"']?"
        ),
    ),
    (
        "email",
        re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b"),
    ),
    (
        "ipv4_private",
        re.compile(
            r"\b(?:10(?:\.\d{1,3}){3}|192\.168(?:\.\d{1,3}){2}|"
            r"172\.(?:1[6-9]|2\d|3[01])(?:\.\d{1,3}){2})\b"
        ),
    ),
)


def redact(text: str) -> str:
    """Return ``text`` with credential-like values replaced."""
    if not text:
        return text
    result = text
    for name, pattern in _PATTERNS:
        if name == "password_assignment":
            # Keep the key name, redact only the value.
            result = pattern.sub(lambda m: m.group(0).replace(m.group(1), REDACTED), result)
        else:
            result = pattern.sub(f"[REDACTED:{name}]", result)
    return result


class SecretRedactingFilter(logging.Filter):
    """Scrub credentials and PII from log messages and tracebacks."""

    def filter(self, record: logging.LogRecord) -> bool:  # noqa: A003
        try:
            message = record.getMessage()
        except Exception:  # pragma: no cover - defensive
            message = str(record.msg)
        record.msg = redact(message)
        record.args = ()
        if record.exc_info and record.exc_info[1] is not None:
            exc = record.exc_info[1]
            # Redact the exception text while preserving type information.
            record.exc_text = redact(f"{type(exc).__name__}: {exc}")
            record.exc_info = None
        return True


# Extra structured fields are only surfaced when explicitly attached by a caller,
# never inferred from arbitrary arguments (which could carry secrets).
_STRUCTURED_KEYS = ("request_id", "event", "duration_ms", "status", "path", "method")


class JsonLogFormatter(logging.Formatter):
    """Render records as single-line JSON for machine parsing.

    The message has already passed through :class:`SecretRedactingFilter`, so the
    JSON payload never contains a credential. Structured fields are copied only
    from an explicit allowlist.
    """

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "ts": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for key in _STRUCTURED_KEYS:
            value = getattr(record, key, None)
            if value is not None:
                payload[key] = value
        if record.exc_text:
            payload["exception"] = record.exc_text
        return json.dumps(payload, ensure_ascii=False, default=str)


def configure_logging(
    level: str = "INFO",
    extra_handlers: Iterable[logging.Handler] = (),
    *,
    json_output: bool = False,
) -> None:
    """Configure root logging with redaction applied to every handler.

    Idempotent: repeated calls replace the AEGIS-managed handler instead of
    stacking duplicates (tests construct many isolated applications). When
    ``json_output`` is true records are emitted as JSON (local-only; no shipping).
    """
    root = logging.getLogger()
    root.setLevel(level.upper())

    if json_output:
        formatter: logging.Formatter = JsonLogFormatter()
    else:
        formatter = logging.Formatter(
            fmt="%(asctime)s %(levelname)-8s %(name)s %(message)s",
            datefmt="%Y-%m-%dT%H:%M:%S%z",
        )

    for handler in list(root.handlers):
        if getattr(handler, "_aegis_managed", False):
            root.removeHandler(handler)

    handlers: list[logging.Handler] = [logging.StreamHandler(sys.stderr)]
    handlers.extend(extra_handlers)

    for handler in handlers:
        handler.setFormatter(formatter)
        handler.addFilter(SecretRedactingFilter())
        handler._aegis_managed = True  # type: ignore[attr-defined]
        root.addHandler(handler)

    # Uvicorn's access formatter expects a specific args tuple; the redaction
    # filter rewrites args, which breaks it. Disable access logs and rely on the
    # structured request log emitted by SecurityHeadersMiddleware instead.
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)
