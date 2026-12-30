"""Credential words without a secret must not be masked."""

from __future__ import annotations

import pytest

from app.privacy_engine.contracts import SECRET_CATEGORIES, Category
from app.privacy_engine.detectors import detect

_SECRETISH = SECRET_CATEGORIES | {Category.POSSIBLE_SECRET}


@pytest.mark.parametrize(
    "text",
    [
        "sort_key = created_at",
        "cache_key = user_profile_page",
        "primary_key: order_number",
        "password: ********",
        "PASSWORD=••••••••",
        "password = getpass.getpass()",
        "token = request.headers.get('Authorization')",
    ],
)
def test_no_secret_is_reported(text: str) -> None:
    assert [f for f in detect(text) if f.category in _SECRETISH] == []


@pytest.mark.parametrize(
    "text",
    ["api_key = q7_zk2_mm9x", "key = Ab3$xy9Qm", "password = blue_horse_staple"],
)
def test_real_looking_values_are_still_hidden(text: str) -> None:
    assert [f for f in detect(text) if f.category in _SECRETISH]
