"""Unit tests for D6 preview item and mask helpers."""

from __future__ import annotations

from pathlib import Path

from app.encrypted_storage.blob_store import BlobStoreFactory
from app.privacy_engine.contracts import SECRET_CATEGORIES, Category, Finding
from app.privacy_engine.sanitizer import sanitize
from app.privacy_engine.service import build_report
from app.privacy_engine.tokenmap import TokenVault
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


def _vault(tmp_path: Path, workspace: str = "ws") -> TokenVault:
    return TokenVault.open(workspace, blobs=BlobStoreFactory(tmp_path / "blobs", b"M" * 32))


def _finding(category: Category, text: str, value: str) -> Finding:
    start = text.index(value)
    return Finding(category, start, start + len(value), "test", 0.9, 1, value)


def _body(vault: TokenVault, text: str, findings: list[Finding]):
    return sanitize(text, build_report(findings), vault=vault)


def _payload_tokens(vault: TokenVault, text: str, result) -> set[str]:
    tokens: set[str] = set()
    for replacement in result.replacements:
        category = Category(str(replacement["category"]))
        if category in SECRET_CATEGORIES:
            continue
        start, end = int(replacement["start"]), int(replacement["end"])  # type: ignore[arg-type]
        tokens.add(vault.token_for(category, text[start:end]))
    return tokens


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
    email_text = "alice@example.test"
    secret_text = "secret-key-fake"
    email_result = sanitize(
        email_text,
        build_report([_finding(Category.EMAIL, email_text, email_text)]),
        vault=vault,  # type: ignore[arg-type]
    )
    secret_result = sanitize(
        secret_text,
        build_report([_finding(Category.API_KEY, secret_text, secret_text)]),
        vault=vault,  # type: ignore[arg-type]
    )
    items, allowed = _review_items(
        [(email_text, email_result), (secret_text, secret_result)], vault, unmask=[]  # type: ignore[arg-type]
    )
    email = next(item for item in items if item["category"] == "email")
    secret = next(item for item in items if item["category"] == "api_key")
    assert email["action"] == "tokenized" and email["can_unmask"] is True
    assert secret["action"] == "redacted" and secret["can_unmask"] is False
    assert allowed == set()


def test_review_items_only_allows_requested_known_reversible_token(tmp_path) -> None:
    vault = _vault(tmp_path)
    text = "Asha Verma wrote the note."
    result = _body(vault, text, [_finding(Category.PERSON, text, "Asha Verma")])
    bodies = [(text, result)]
    first, _ = _review_items(bodies, vault, unmask=[])
    token = str(first[0]["id"])
    second, allowed = _review_items(bodies, vault, unmask=[token, "unknown-id"])
    assert second[0]["id"] == token
    assert allowed == {token}


def test_every_payload_token_has_exactly_one_item_and_unmask_removes_all(tmp_path) -> None:
    """Every token in the payload has one item; unmasking all items clears them."""
    vault = _vault(tmp_path)
    question = "Contact Asha Verma at asha@example.com."
    sources = "Asha Verma leads it. Reach the team at team@example.org."
    q_findings = [
        _finding(Category.PERSON, question, "Asha Verma"),
        _finding(Category.EMAIL, question, "asha@example.com"),
    ]
    s_findings = [
        _finding(Category.PERSON, sources, "Asha Verma"),
        _finding(Category.EMAIL, sources, "team@example.org"),
    ]
    q_result = _body(vault, question, q_findings)
    s_result = _body(vault, sources, s_findings)
    bodies = [(question, q_result), (sources, s_result)]
    items, _ = _review_items(bodies, vault, unmask=[])

    payload_tokens = _payload_tokens(vault, question, q_result) | _payload_tokens(
        vault, sources, s_result
    )
    item_ids = {str(item["id"]) for item in items}
    # Every token in the payload has a matching item, and tokens are unique ids.
    assert payload_tokens <= item_ids
    reversible_ids = [str(i["id"]) for i in items if i["can_unmask"]]
    assert len(reversible_ids) == len(set(reversible_ids))

    # Unmasking every reversible item removes every token.
    all_ids = [str(item["id"]) for item in items if item["can_unmask"]]
    _, allowed = _review_items(bodies, vault, unmask=all_ids)
    assert allowed == set(all_ids) == payload_tokens


def test_question_and_source_positions_are_not_compared(tmp_path) -> None:
    """A secret in the question at a source-name position must not hide the name.

    The old code compared raw finding offsets across bodies: a secret in the
    question starting at the same offset as a source name suppressed that name's
    item. Items are built per body, so both survive.
    """
    vault = _vault(tmp_path)
    secret_text = "AKIAIOSFODNN7EXAMPLE"
    name_text = "Asha Verma"
    q_result = _body(vault, secret_text, [_finding(Category.API_KEY, secret_text, secret_text)])
    s_result = _body(vault, name_text, [_finding(Category.PERSON, name_text, name_text)])
    items, _ = _review_items([(secret_text, q_result), (name_text, s_result)], vault, unmask=[])
    categories = {str(item["category"]) for item in items}
    assert "api_key" in categories
    assert "person" in categories, "a secret must not hide an unrelated same-position name"


def test_three_word_name_yields_one_item_and_one_token(tmp_path) -> None:
    vault = _vault(tmp_path)
    name = "Asha Kumari Verma"
    result = _body(vault, name, [_finding(Category.PERSON, name, name)])
    items, _ = _review_items([(name, result)], vault, unmask=[])
    assert len(items) == 1
    assert items[0]["count"] == 1
    assert items[0]["id"] == vault.token_for(Category.PERSON, name)
