"""Unit tests for local detection with labelled fixtures.

These tests assert both that real secrets are found (recall) and that common
non-secrets are not (false-positive controls). "No findings" is never treated as a
safety guarantee, only as the absence of a match for the tested patterns.
"""

from __future__ import annotations

import pytest

from app.privacy_engine.contracts import SECRET_CATEGORIES, Category
from app.privacy_engine.detectors import detect


def _categories(text: str) -> set[Category]:
    return {f.category for f in detect(text)}


def test_detects_private_key() -> None:
    text = "-----BEGIN RSA PRIVATE KEY-----\nMIIEowIBAAKCAQEA\n-----END RSA PRIVATE KEY-----"
    assert Category.PRIVATE_KEY in _categories(text)


def test_detects_each_of_multiple_private_key_blocks() -> None:
    block = "-----BEGIN RSA PRIVATE KEY-----\nbody\n-----END RSA PRIVATE KEY-----"
    findings = [f for f in detect(f"{block}\n{block}") if f.category is Category.PRIVATE_KEY]
    assert len(findings) == 2


def test_unclosed_private_key_marker_is_not_reported() -> None:
    assert Category.PRIVATE_KEY not in _categories("-----BEGIN RSA PRIVATE KEY-----\nno end")
    # A mismatched algorithm must not pair BEGIN with a different END.
    assert Category.PRIVATE_KEY not in _categories(
        "-----BEGIN RSA PRIVATE KEY-----\nbody\n-----END EC PRIVATE KEY-----"
    )


def test_detection_is_linear_on_adversarial_input() -> None:
    """A pathological document must not make detection quadratic (DoS guard)."""
    import time

    adversarial = "-----BEGIN PRIVATE KEY-----" * 2000 + "123-456-" * 8000
    started = time.perf_counter()
    detect(adversarial)
    elapsed = time.perf_counter() - started
    assert elapsed < 2.0, f"detect took {elapsed:.2f}s on adversarial input"


def test_detects_aws_github_slack_jwt() -> None:
    assert Category.AWS_ACCESS_KEY in _categories("key AKIAIOSFODNN7EXAMPLE done")
    assert Category.GITHUB_TOKEN in _categories("t=ghp_" + "a" * 36)
    assert Category.SLACK_TOKEN in _categories("xoxb-1234567890-abcdef")
    jwt = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c"
    assert Category.JWT in _categories(jwt)


def test_detects_bearer_and_api_key() -> None:
    assert Category.BEARER_TOKEN in _categories("Authorization: Bearer abcdef0123456789XYZ")
    assert Category.API_KEY in _categories("sk-proj-abcdefghijklmnopqrstuvwxyz012345")


def test_detects_connection_string_and_password() -> None:
    assert Category.CONNECTION_STRING in _categories(
        "postgresql://admin:s3cr3t@db.internal:5432/prod"
    )
    assert Category.PASSWORD_ASSIGNMENT in _categories("password=hunter2secret")


def test_detects_email_and_private_ip() -> None:
    assert Category.EMAIL in _categories("contact jane.doe@example.com")
    assert Category.IPV4_PRIVATE in _categories("host 10.0.0.5 reachable")


def test_credit_card_requires_valid_luhn() -> None:
    assert Category.CREDIT_CARD in _categories("card 4111 1111 1111 1111")
    # Invalid checksum must not be reported as a card.
    assert Category.CREDIT_CARD not in _categories("number 4111 1111 1111 1112")


def test_iban_requires_mod97() -> None:
    assert Category.IBAN in _categories("IBAN GB82 WEST 1234 5698 7654 32")
    assert Category.IBAN not in _categories("IBAN GB82 WEST 1234 5698 7654 31")


def test_ssn_detected() -> None:
    assert Category.SSN in _categories("ssn 123-45-6789")


def test_high_entropy_secret_detected_but_prose_not() -> None:
    assert Category.HIGH_ENTROPY_SECRET in _categories(
        "token Zx9Qw8Er7Ty6Ui5Op4As3Df2Gh1Jk0Lm"
    )
    # A long lowercase dictionary word must not be flagged.
    assert Category.HIGH_ENTROPY_SECRET not in _categories(
        "internationalization localizations"
    )


def test_findings_are_sorted_and_offsets_slice_correctly() -> None:
    text = "email a@b.com then password=topsecretvalue and key AKIAIOSFODNN7EXAMPLE"
    findings = detect(text)
    assert findings == sorted(findings, key=lambda f: (f.start, f.end))
    for finding in findings:
        assert text[finding.start : finding.end] == finding.match


def test_no_findings_on_plain_prose() -> None:
    text = "The system architecture uses a modular monolith with clear boundaries."
    assert detect(text) == []


def test_empty_text_has_no_findings() -> None:
    assert detect("") == []


def test_secret_categories_are_flagged_as_secrets() -> None:
    findings = detect("key AKIAIOSFODNN7EXAMPLE")
    assert any(f.category in SECRET_CATEGORIES for f in findings)


@pytest.mark.parametrize(
    "text",
    [
        "sk-proj-" + "a" * 30,
        "AKIA" + "A" * 16,
        "ghp_" + "b" * 36,
    ],
)
def test_common_secret_fixtures_are_all_detected(text: str) -> None:
    assert detect(text), f"expected a finding for {text[:10]}…"
