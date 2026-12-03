"""Unit tests for log redaction."""

from __future__ import annotations

import logging

from app.core.logging import SecretRedactingFilter, configure_logging, redact


def test_redacts_api_keys() -> None:
    text = "key=sk-proj-abcdefghijklmnopqrstuvwxyz0123456789"
    assert "sk-proj-" not in redact(text)


def test_redacts_passwords_but_keeps_key_name() -> None:
    result = redact("password=hunter2!secret")
    assert "hunter2!secret" not in result
    assert "password" in result.lower()


def test_redacts_private_keys() -> None:
    text = (
        "-----BEGIN RSA PRIVATE KEY-----\nMIIEow\n-----END RSA PRIVATE KEY-----"
    )
    assert "MIIEow" not in redact(text)


def test_redacts_connection_strings() -> None:
    text = "postgresql://admin:s3cr3t@db.internal:5432/prod"
    assert "s3cr3t" not in redact(text)


def test_redacts_email_addresses() -> None:
    assert "jane.doe@example.com" not in redact("contact jane.doe@example.com")


def test_filter_scrubs_exception_arguments() -> None:
    record = logging.LogRecord(
        name="test",
        level=logging.ERROR,
        pathname=__file__,
        lineno=1,
        msg="failed with token=%s",
        args=("sk-live-0123456789abcdefghijklmnop",),
        exc_info=None,
    )
    SecretRedactingFilter().filter(record)
    assert "sk-live" not in record.getMessage()


def test_configure_logging_is_idempotent() -> None:
    root = logging.getLogger()
    original_handlers = list(root.handlers)
    original_level = root.level
    try:
        configure_logging("INFO")
        first = len(root.handlers)
        configure_logging("INFO")
        assert len(root.handlers) == first
        managed = [h for h in root.handlers if getattr(h, "_aegis_managed", False)]
        assert len(managed) == 1
    finally:
        for handler in list(root.handlers):
            if getattr(handler, "_aegis_managed", False):
                root.removeHandler(handler)
        for handler in original_handlers:
            root.addHandler(handler)
        root.setLevel(original_level)


def test_configure_logging_quiets_uvicorn_access() -> None:
    # The redaction filter rewrites record args, which breaks uvicorn's access
    # formatter. Access logging is disabled in favour of the middleware log.
    configure_logging("INFO")
    assert logging.getLogger("uvicorn.access").level == logging.WARNING
