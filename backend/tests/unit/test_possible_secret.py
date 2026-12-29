"""The POSSIBLE_SECRET safety net: secret-looking values near a credential word."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.encrypted_storage.blob_store import BlobStoreFactory
from app.privacy_engine.contracts import (
    REVERSIBLE_CATEGORIES,
    SECRET_CATEGORIES,
    Category,
)
from app.privacy_engine.detectors import detect
from app.privacy_engine.sanitizer import sanitize
from app.privacy_engine.service import build_report
from app.privacy_engine.tokenmap import TokenVault


def _possible(text: str) -> list[str]:
    return [text[f.start : f.end] for f in detect(text) if f.category is Category.POSSIBLE_SECRET]


def _hidden(text: str, value: str) -> bool:
    start = text.index(value)
    covered = {i for f in detect(text) for i in range(f.start, f.end)}
    return all(start + i in covered for i, c in enumerate(value) if c.isalnum())


def test_possible_secret_is_reversible_not_permanent() -> None:
    assert Category.POSSIBLE_SECRET in REVERSIBLE_CATEGORIES
    assert Category.POSSIBLE_SECRET not in SECRET_CATEGORIES


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("my pw is Tr0ub4dor&3 as agreed", "Tr0ub4dor&3"),
        ("Login: admin / Qx7!mmpp2", "Qx7!mmpp2"),
        ("New joiner credentials - asmith - Mango$77river", "Mango$77river"),
        ("db_pass Zz9$kk22aa", "Zz9$kk22aa"),
        ("The passcode for the lab door\nXy7#pq9wer", "Xy7#pq9wer"),
        ("| user | password |\n|---|---|\n| a | Ab1@xyz9 |\n| b | Cd2#uvw8 |", "Cd2#uvw8"),
        ("user,password\nbob,Hj3$kkk9", "Hj3$kkk9"),
        ("<secretValue>\n  Kite!2088blue\n</secretValue>", "Kite!2088blue"),
        ("apiTokenBackup Pl0ver-Stone-91", "Pl0ver-Stone-91"),
    ],
)
def test_secret_looking_value_near_a_credential_word(text: str, value: str) -> None:
    assert _hidden(text, value), _possible(text)


@pytest.mark.parametrize(
    "text",
    [
        "Reset your password before 2026-12-31 using the multi-factor app.",
        "The user's password isn't stored; see docs/auth.md for the flow.",
        "Login page is at https://portal.example.com/signin for all staff.",
        "Set API_KEY from os.environ['API_KEY'] and password = ${DB_PASSWORD}.",
        "Rotate tokens every 90-days with AES-256 and SHA-256.",
        "Login page v2.3.1 fails on Win11, ticket INC0012345.",
        "Set the s3_secret_key setting and the client_id before login.",
        "compass N45-east and passenger A12-seat on Friday",
        "The secretary moved to B12-floor3 last week.",
        "password: <your-password> or password: {{vault_password}}",
        "A password must have 8-characters, one digit and one symbol.",
    ],
)
def test_ordinary_text_near_a_credential_word_is_left_alone(text: str) -> None:
    assert _possible(text) == []


def test_no_credential_word_means_no_guess() -> None:
    assert _possible("Part number Zz9$kk22aa is out of stock") == []


def test_exact_rules_win_and_stay_permanent() -> None:
    text = "password=Winter@2026secret and token ghp_abcdefghijklmnopqrstuvwxyz0123456789"
    categories = {f.category for f in detect(text)}
    assert Category.PASSWORD_ASSIGNMENT in categories
    assert Category.GITHUB_TOKEN in categories
    assert Category.POSSIBLE_SECRET not in categories


def test_email_near_login_stays_an_email() -> None:
    assert _possible("login: ravi.k9@example.com") == []


def test_guess_is_tokenised_so_it_can_be_shown(tmp_path: Path) -> None:
    text = "my pw is Tr0ub4dor&3 as agreed"
    vault = TokenVault.open("ws", blobs=BlobStoreFactory(tmp_path, b"k" * 32))
    result = sanitize(text, build_report(detect(text)), vault=vault)
    assert "Tr0ub4dor" not in result.text
    assert "[[AEGIS:TOKEN:" in result.text
    assert [r["action"] for r in result.replacements] == ["tokenized"]


def test_long_single_line_stays_linear() -> None:
    import time

    text = ("password " + "a1-" * 40_000) + " " + "x9= " * 20_000
    started = time.perf_counter()
    detect(text)
    assert time.perf_counter() - started < 5.0
