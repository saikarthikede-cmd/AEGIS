"""Unit tests for D6 preview item and mask helpers."""

from __future__ import annotations

from app.privacy_engine.contracts import Category, Finding
from app.provider_gateway.preview_service import _review_items, _user_marked_findings


class FakeVault:
    def __init__(self) -> None:
        self._values: dict[tuple[str, str], str] = {}

    def token_for(self, category: Category, value: str) -> str:
        key = (category.value, value)
        if key not in self._values:
            token = f"[[AEGIS:TOKEN:{len(self._values):032x}]]"
            self._values[key] = token
        return self._values[key]


def test_user_marked_findings_emits_spans_without_logs() -> None:
    text = "Review Cedar Harbor once."
    findings = _user_marked_findings(text, ["Cedar Harbor"])
    assert len(findings) == 1
    assert findings[0].category is Category.USER_MARKED
    assert text[findings[0].start:findings[0].end] == "Cedar Harbor"


def test_user_marked_invalid_length_is_rejected() -> None:
    try:
        _user_marked_findings("text", ["x"])
    except ValueError as exc:
        assert str(exc) == "extra_mask_invalid_length"
    else:
        raise AssertionError("expected invalid extra mask error")


def test_review_items_mark_secrets_non_unmaskable_and_reversible_unmaskable() -> None:
    vault = FakeVault()
    findings = [
        Finding(Category.EMAIL, 0, 17, "email", 0.9, 1, "alice@example.test"),
        Finding(Category.API_KEY, 18, 38, "api_key", 0.9, 1, "secret-key-fake"),
    ]
    items, allowed = _review_items(findings, vault, unmask=[])
    email = next(item for item in items if item["category"] == "email")
    secret = next(item for item in items if item["category"] == "api_key")
    assert email["action"] == "tokenized" and email["can_unmask"] is True
    assert secret["action"] == "redacted" and secret["can_unmask"] is False
    assert allowed == set()


def test_review_items_only_allows_requested_known_reversible_token() -> None:
    vault = FakeVault()
    finding = Finding(Category.PERSON, 0, 10, "person", 0.9, 1, "Asha Verma")
    first, _ = _review_items([finding], vault, unmask=[])
    token = str(first[0]["id"])
    second, allowed = _review_items([finding], vault, unmask=[token, "unknown-id"])
    assert second[0]["id"] == token
    assert allowed == {token}
