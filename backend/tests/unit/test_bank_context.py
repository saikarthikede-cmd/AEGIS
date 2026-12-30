"""Bank accounts labelled in identifiers, transfers, or beside an IFSC."""

from __future__ import annotations

import pytest

from app.privacy_engine.contracts import SECRET_CATEGORIES, Category
from app.privacy_engine.detectors import detect


def _hidden_as_secret(text: str, value: str) -> bool:
    start = text.index(value)
    covered = {
        i for f in detect(text) if f.category in SECRET_CATEGORIES for i in range(f.start, f.end)
    }
    return all(start + i in covered for i, c in enumerate(value) if c.isalnum())


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("bank_account = 50100234567891", "50100234567891"),
        ('"beneficiaryAccountNo": "123456789012"', "123456789012"),
        ("acct_num,912010045678123", "912010045678123"),
        ("Send by NEFT to 30211098765 today", "30211098765"),
        ("RTGS credit 001234567890123 confirmed", "001234567890123"),
        ("IMPS to 9876501234567 failed", "9876501234567"),
        ("Pay 445566778899 HDFC0001234 by Friday", "445566778899"),
        ("HDFC0001234 | Ravi | 4455667788", "4455667788"),
    ],
)
def test_bank_account_is_found(text: str, value: str) -> None:
    assert _hidden_as_secret(text, value)


@pytest.mark.parametrize(
    "text",
    [
        "accounting_batch 123456789",
        "Order 445566778899 shipped on Friday",
        "discount_count = 123456789",
    ],
)
def test_long_numbers_without_banking_context_are_not_accounts(text: str) -> None:
    assert Category.BANK_ACCOUNT not in {f.category for f in detect(text)}, text
