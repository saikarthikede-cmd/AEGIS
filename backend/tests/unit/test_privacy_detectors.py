"""Unit tests for local detection with labelled fixtures.

These tests assert both that real secrets are found (recall) and that common
non-secrets are not (false-positive controls). "No findings" is never treated as a
safety guarantee, only as the absence of a match for the tested patterns.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from app.encrypted_storage.blob_store import BlobStoreFactory
from app.privacy_engine.contracts import SECRET_CATEGORIES, Category
from app.privacy_engine.detectors import detect
from app.privacy_engine.sanitizer import sanitize
from app.privacy_engine.service import build_report
from app.privacy_engine.tokenmap import TokenVault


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


@pytest.mark.parametrize(
    "text",
    [
        "password: [REDACTED:password_assignment]",
        "api_key=[REDACTED:api_key], next",
        "secret: [[AEGIS:TOKEN:0a1b2c3d]]",
    ],
)
def test_labelled_value_skips_complete_aegis_markers(text: str) -> None:
    """A complete AEGIS marker/token must not be re-detected as a secret.

    Otherwise a sanitized payload keeps matching its own placeholder and every
    labelled password or key is denied by policy rule R3 forever.
    """
    assert Category.PASSWORD_ASSIGNMENT not in _categories(text)


@pytest.mark.parametrize(
    "text",
    [
        "password: Winter@2026",
        "password: [REDACTED:x]Secret123",
        'password="[REDACTEDnot"',
    ],
)
def test_labelled_value_still_detects_non_marker_values(text: str) -> None:
    """Only a *complete* marker is skipped; a real or partial value is found."""
    assert Category.PASSWORD_ASSIGNMENT in _categories(text)


# One representative sample per secret category, used to prove that sanitizing a
# value cannot leave behind a re-detectable secret of the same category.
_SECRET_SAMPLES: dict[Category, str] = {
    Category.PRIVATE_KEY: (
        "-----BEGIN RSA PRIVATE KEY-----\nMIIEowIBAAKCAQEA\n-----END RSA PRIVATE KEY-----"
    ),
    Category.API_KEY: "sk-proj-abcdefghijklmnopqrstuvwxyz012345",
    Category.AWS_ACCESS_KEY: "key AKIAIOSFODNN7EXAMPLE end",
    Category.BEARER_TOKEN: "Authorization: Bearer abcdef0123456789XYZ",
    Category.GITHUB_TOKEN: "t=ghp_" + "a" * 36,
    Category.SLACK_TOKEN: "xoxb-1234567890-abcdef",
    Category.JWT: (
        "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0."
        "SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c"
    ),
    Category.CONNECTION_STRING: "postgresql://admin:s3cr3t@db.internal:5432/prod",
    Category.PASSWORD_ASSIGNMENT: "password=Winter@2026secret",
    Category.HIGH_ENTROPY_SECRET: "token Zx9Qw8Er7Ty6Ui5Op4As3Df2Gh1Jk0Lm",
    Category.CREDIT_CARD: "card 4111 1111 1111 1111",
    Category.IBAN: "IBAN GB82 WEST 1234 5698 7654 32",
    Category.SSN: "ssn 123-45-6789",
    Category.AADHAAR: "Aadhaar number: 2345 6789 0124",
    Category.PAN: "PAN ABCPK1234F is on file.",
    Category.BANK_ACCOUNT: "Account number 50100234567891 for payout.",
    Category.UPI_ID: "Pay to UPI ID asha.verma@okaxis today.",
}


def test_every_secret_category_sample_is_detected() -> None:
    missing = [c for c in SECRET_CATEGORIES if c not in _SECRET_SAMPLES]
    assert not missing, f"missing sample for {missing}"
    for category, text in _SECRET_SAMPLES.items():
        assert category in _categories(text), f"sample for {category} not detected"


@pytest.mark.parametrize("category", sorted(SECRET_CATEGORIES, key=lambda c: c.value))
def test_sanitized_secret_is_not_re_detected(tmp_path: Path, category: Category) -> None:
    """Sanitize one sample of every secret category, then detect again.

    No secret category may remain in the sanitized output. This is the invariant
    that keeps residual-secret detection (and policy rule R3) from blocking a
    correctly sanitized payload.
    """
    text = _SECRET_SAMPLES[category]
    blobs = BlobStoreFactory(tmp_path / "blobs", b"M" * 32)
    vault = TokenVault.open("ws", blobs=blobs)
    with vault.transaction():
        result = sanitize(text, build_report(detect(text)), vault=vault)
        vault.save()

    residual = {f.category for f in detect(result.text)} & SECRET_CATEGORIES
    assert not residual, (
        f"{category.value} left re-detectable secrets {sorted(c.value for c in residual)} "
        f"in {result.text!r}"
    )


# --- v1.2 rules: a match test and a near miss for each ------------------------
def test_aadhaar_requires_verhoeff_or_label() -> None:
    assert Category.AADHAAR in _categories("Aadhaar number: 2345 6789 0124")
    assert Category.AADHAAR in _categories("UID 2345 6789 0124 on file")
    assert Category.AADHAAR in _categories("Aadhaar 234567890123 noted")  # labelled, bad check
    # A 12-digit run with a failing check and no label is not reported.
    assert Category.AADHAAR not in _categories("reference 234567890123 today")
    # Labelled fallback still fires for a group whose first digit is 0 or 1.
    assert Category.AADHAAR in _categories("Aadhaar 034567890124 noted")
    assert Category.AADHAAR in _categories("UID 1345 6789 0124 on file")
    # Unlabelled, leading 0/1, failing check: not reported.
    assert Category.AADHAAR not in _categories("group 034567890124 unlabelled")


def test_pan_requires_shape_and_fourth_letter() -> None:
    assert Category.PAN in _categories("PAN ABCPK1234F is on file")
    assert Category.PAN in _categories("PAN AAACZ9876Q")  # fourth letter Z is allowed
    # Fourth letter outside the allowed set is only reported when PAN is nearby.
    assert Category.PAN not in _categories("code ABCDE1234F")
    assert Category.PAN in _categories("PAN code ABCDE1234F")
    assert Category.PAN not in _categories("ORDER 12345ABCDE")


def test_gstin_requires_checksum() -> None:
    assert Category.GSTIN in _categories("GSTIN: 29ABCPK1234F1Z1")
    assert Category.GSTIN not in _categories("GSTIN: 29ABCPK1234F1Z2")


def test_gstin_state_code_must_be_01_to_38() -> None:
    def _check(first14: str) -> str:
        alphabet = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
        total = 0
        for index, char in enumerate(first14):
            product = alphabet.index(char) * (2 if index % 2 else 1)
            quotient, remainder = divmod(product, 36)
            total += quotient + remainder
        return alphabet[(36 - total % 36) % 36]

    for valid_state in ("01", "29", "38"):
        first14 = f"{valid_state}ABCPK1234F1Z"
        value = first14 + _check(first14)
        assert Category.GSTIN in _categories(f"GSTIN {value}"), valid_state
    for bad_state in ("00", "39", "99"):
        first14 = f"{bad_state}ABCPK1234F1Z"
        value = first14 + _check(first14)
        # The checksum is still valid, but the state code is out of range.
        assert Category.GSTIN not in _categories(f"GSTIN {value}"), bad_state


def test_ifsc_shape() -> None:
    assert Category.IFSC in _categories("IFSC HDFC0001234 used")
    assert Category.IFSC not in _categories("code HDFC1001234 used")


def test_upi_needs_known_handle_or_label() -> None:
    assert Category.UPI_ID in _categories("Pay to UPI ID asha.verma@okaxis today")
    assert Category.UPI_ID in _categories("UPI 9988776655@randombank now")
    # A known handle is caught even with no UPI/VPA label nearby.
    assert Category.UPI_ID in _categories("send it to asha@okaxis today")
    # An ordinary email (dotted domain) is an email, not a UPI ID.
    categories = _categories("write to asha.verma@example.com")
    assert Category.EMAIL in categories and Category.UPI_ID not in categories
    # An unknown handle with no UPI/VPA context is not a UPI ID.
    assert Category.UPI_ID not in _categories("handle asha@randombank here")


@pytest.mark.parametrize("punctuation", [".", ",", ")", ";", "!", "?", ".\nNext line."])
def test_upi_followed_by_sentence_punctuation_is_masked(punctuation: str) -> None:
    """A UPI ID at the end of a sentence must still be masked.

    The trailing period is sentence punctuation, not part of the handle; the
    masked span must exclude it so the text is not over-redacted.
    """
    text = f"Pay to UPI asha.verma@okaxis{punctuation}"
    findings = [f for f in detect(text) if f.category is Category.UPI_ID]
    assert findings, f"UPI not detected before {punctuation!r}"
    assert findings[0].match == "asha.verma@okaxis"


def test_email_is_never_matched_as_upi_even_with_punctuation() -> None:
    """A dotted-domain email must stay an email, never a UPI ID."""
    for text in (
        "write to asha.verma@example.com.",
        "mail (asha.verma@example.com)",
        "reply to asha.verma@example.com; thanks",
    ):
        categories = _categories(text)
        assert Category.EMAIL in categories, text
        assert Category.UPI_ID not in categories, text


def test_bank_account_needs_keyword_context() -> None:
    assert Category.BANK_ACCOUNT in _categories("Account number 50100234567891")
    assert Category.BANK_ACCOUNT in _categories("A/c 912010045678901 for NEFT")
    assert Category.BANK_ACCOUNT not in _categories("reference 50100234567891")


def test_bank_account_grouped_with_spaces_or_dashes() -> None:
    assert Category.BANK_ACCOUNT in _categories("Account number 5010 0234 5678 91")
    assert Category.BANK_ACCOUNT in _categories("A/c 5010-0234-5678-91 for NEFT")
    assert Category.BANK_ACCOUNT in _categories("Savings 5010 0234 5678 91 opened")
    # Grouping with no account keyword nearby is not an account number.
    assert Category.BANK_ACCOUNT not in _categories("reference 5010 0234 5678 91")
    # A grouped run whose compacted length is out of range is not an account.
    assert Category.BANK_ACCOUNT not in _categories("Account 5010 0234")


def test_indian_mobile_prefix_and_bare() -> None:
    assert Category.PHONE in _categories("Call +91 98765 43210")
    assert Category.PHONE in _categories("Call 98451-23456")
    assert Category.PHONE in _categories("WhatsApp 9812345678 now")
    # A bare 10-digit number is still caught by the retained US-style phone rule;
    # the Indian-specific rule only adds confidence for prefixed/separated forms.
    assert Category.PHONE in _categories("order 9812345678 shipped")


def test_indian_mobile_with_bracketed_country_code() -> None:
    """The country code may be bracketed: "(+91) 98765 43210"."""
    findings = [f for f in detect("Call (+91) 98765 43210 now") if f.category is Category.PHONE]
    assert findings, "bracketed country-code phone not detected"
    assert findings[0].match == "(+91) 98765 43210"
    assert Category.PHONE in _categories("Phone: (+91)9876543210.")
    assert Category.PHONE in _categories("Reach (+91) 98765 43210, thanks")


def test_indian_mobile_near_misses() -> None:
    # 9 digits, a leading 5, and non-mobile lengths are not phone numbers.
    assert Category.PHONE not in _categories("code 512345678 here")
    assert Category.PHONE not in _categories("value 98765 short")
    assert Category.PHONE not in _categories("serial 98765432101234 long")


def test_amex_and_issuer_cards() -> None:
    assert Category.CREDIT_CARD in _categories("Amex 3782 822463 10005")
    assert Category.CREDIT_CARD in _categories("card 4111 1111 1111 1111")
    # 15 digits with a non-Amex prefix are not cards.
    assert Category.CREDIT_CARD not in _categories("id 1234 567890 12345")


def test_card_issuer_and_luhn_near_misses() -> None:
    # Valid issuer/length but a failing Luhn check is not a card.
    assert Category.CREDIT_CARD not in _categories("order 4111111111111112")
    # No known issuer prefix.
    assert Category.CREDIT_CARD not in _categories("num 1234567890123")
    # Visa with an unsupported length (14 digits).
    assert Category.CREDIT_CARD not in _categories("num 41111111111111")
    # RuPay (65) and a 19-digit Visa are supported.
    assert Category.CREDIT_CARD in _categories("num 6521000000000007")
    assert Category.CREDIT_CARD in _categories("num 4111111111111111110")


def test_public_ipv4_excludes_private_and_version() -> None:
    assert Category.IPV4_PUBLIC in _categories("gateway 203.0.113.45")
    assert Category.IPV4_PUBLIC in _categories("client 8.8.4.4 today")
    assert Category.IPV4_PUBLIC not in _categories("host 10.0.0.5")
    assert Category.IPV4_PUBLIC not in _categories("host 127.0.0.1")
    assert Category.IPV4_PUBLIC not in _categories("version 1.2.3.4 released")
    assert Category.IPV4_PUBLIC not in _categories("bad address 999.1.1.1")


def test_password_setting_matches_whole_identifier() -> None:
    for text in (
        "DB_PASSWORD=Sup3rSecret!",
        "JWT_SECRET=k9fQ2mZx81LpWq",
        "export SMTP_PASS=mailer-Pa55",
        '"smtpPass": "Harbour-Lights-9"',
        "client_secret = 'Zebra!Passw0rd'",
        # Hyphens are allowed in the identifier (e.g. DB-PASSWORD, pass-word).
        "DB-PASSWORD=Sup3rSecret!",
        "my-app-password = Sup3rSecret!",
        "1ST_PASSWORD=Roadrunner#2026",
    ):
        assert Category.PASSWORD_ASSIGNMENT in _categories(text), text


def test_password_setting_ignores_placeholders_and_refs() -> None:
    for text in (
        "password: ${DB_PASSWORD}",
        "SECRET=os.environ['SECRET']",
        "api_key = <your-key>",
        "enable_password = true",
        "password_version = 3",
        'token = "changeme"',
    ):
        assert Category.PASSWORD_ASSIGNMENT not in _categories(text), text


def test_weak_password_value_classes_include_symbols() -> None:
    # A weak word (pass/token/key) needs >= 8 chars and >= 2 character classes;
    # a symbol counts as a class.
    assert Category.PASSWORD_ASSIGNMENT in _categories("key = Aaaa!Bbb")  # lower + symbol
    assert Category.PASSWORD_ASSIGNMENT in _categories("pass = abcdef1!")  # lower+digit+symbol
    # Single-class or too-short values are not credentials.
    assert Category.PASSWORD_ASSIGNMENT not in _categories("key = aaaaaaaa")  # lower only
    assert Category.PASSWORD_ASSIGNMENT not in _categories("token = 12345678")  # digits only
    assert Category.PASSWORD_ASSIGNMENT not in _categories("key = Aaa!Bbb")  # 7 chars


def test_password_in_prose() -> None:
    assert Category.PASSWORD_ASSIGNMENT in _categories("The admin password is Monsoon#2026")
    assert Category.PASSWORD_ASSIGNMENT in _categories("the passcode was Tundra#771")
    assert Category.PASSWORD_ASSIGNMENT in _categories("login password CyanFox42 used")
    # The word 'password' with no actual value nearby is not a finding.
    assert Category.PASSWORD_ASSIGNMENT not in _categories("the password policy is strict")


def test_password_in_imperative_prose() -> None:
    """Instructions like "use passcode X" / "enter the password X" are credentials."""
    assert Category.PASSWORD_ASSIGNMENT in _categories("use passcode Tundra#771")
    assert Category.PASSWORD_ASSIGNMENT in _categories("enter the password Monsoon#2026")
    assert Category.PASSWORD_ASSIGNMENT in _categories("set pwd=Winter#2026Secure now")
    assert Category.PASSWORD_ASSIGNMENT in _categories("type the password Roadrunner#2026")
    # A following function word or ordinary noun is not a credential value.
    for text in (
        "reset your password from Settings",
        "enter the password here",
        "use the password manager",
        "Use password managers wherever possible.",
        "Enter the passcode shown on screen.",
        "Use passcode authentication for guests.",
    ):
        assert Category.PASSWORD_ASSIGNMENT not in _categories(text), text


def test_date_near_account_is_not_a_bank_account() -> None:
    """A date adjacent to an account label must not be swallowed as an account ID."""
    for text in (
        "Account 12-01-2026",
        "Account 2026-12-01-2026",
        "Current account 2026-12-01 31-12-2026",
        "Account 2026-12-01 5010 0234 5678 91",
    ):
        assert Category.BANK_ACCOUNT not in _categories(text), text
    # A date may still be categorized as a date, but it is not a bank account.
    assert Category.BANK_ACCOUNT not in _categories("Account 2026-12-01")
    # A genuine grouped account after the date remains detectable.
    assert Category.BANK_ACCOUNT in _categories("Account date 2026-12-01, number 5010 0234 5678 91")
