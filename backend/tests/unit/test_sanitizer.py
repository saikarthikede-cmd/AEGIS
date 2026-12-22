"""Unit tests for sanitization and token-vault invariants."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.encrypted_storage.blob_store import BlobStoreError, BlobStoreFactory
from app.privacy_engine.contracts import Category
from app.privacy_engine.detectors import detect
from app.privacy_engine.sanitizer import sanitize
from app.privacy_engine.service import build_report
from app.privacy_engine.tokenmap import TokenVault


def _vault(tmp_path: Path, workspace: str, master: bytes = b"M" * 32) -> TokenVault:
    return TokenVault.open(workspace, blobs=BlobStoreFactory(tmp_path / "blobs", master))


def test_secret_redaction_is_irreversible_and_does_not_enter_map(tmp_path: Path) -> None:
    secret = "AKIAIOSFODNN7EXAMPLE"
    text = f"AWS key {secret} is configured"
    vault = _vault(tmp_path, "ws")
    result = sanitize(text, build_report(detect(text)), vault=vault)
    vault.save()

    assert secret not in result.text
    assert "[REDACTED:aws_access_key]" in result.text
    assert vault.size == 0
    assert result.redacted_count == 1


def test_email_tokenization_is_stable_and_reversible_only_locally(tmp_path: Path) -> None:
    email = "jane.doe@example.com"
    text = f"Contact {email} or {email}"
    vault = _vault(tmp_path, "ws")
    result = sanitize(text, build_report(detect(text)), vault=vault)
    vault.save()

    tokens = [part for part in result.text.split() if part.startswith("[[AEGIS:")]
    assert len(tokens) == 2
    assert tokens[0] == tokens[1]
    assert email not in result.text
    assert "EMAIL" not in result.text
    assert vault.resolve(tokens[0]) == email
    assert result.tokenized_count == 2

    # A new vault instance reloads the encrypted mapping.
    reopened = _vault(tmp_path, "ws")
    assert reopened.resolve(tokens[0]) == email


def test_tokenization_is_workspace_scoped(tmp_path: Path) -> None:
    value = "alice@example.com"
    one = _vault(tmp_path, "workspace-one")
    two = _vault(tmp_path, "workspace-two")
    token_one = one.token_for(Category.EMAIL, value)
    token_two = two.token_for(Category.EMAIL, value)
    one.save()
    two.save()
    assert token_one != token_two
    assert one.resolve(token_one) == value
    assert two.resolve(token_one) is None


def test_token_map_ciphertext_contains_no_raw_value(tmp_path: Path) -> None:
    value = "jane.doe@example.com"
    blobs = BlobStoreFactory(tmp_path / "blobs", b"K" * 32)
    vault = TokenVault.open("ws", blobs=blobs)
    vault.token_for(Category.EMAIL, value)
    vault.save()

    path = blobs.for_workspace("ws")._path("privacy:tokenmap:v1")
    assert value.encode() not in path.read_bytes()
    assert blobs.for_workspace("ws").get("privacy:tokenmap:v1")


def test_sanitizer_redacts_secret_but_tokenizes_email(tmp_path: Path) -> None:
    text = "email jane@example.com key AKIAIOSFODNN7EXAMPLE"
    result = sanitize(text, build_report(detect(text)), vault=_vault(tmp_path, "ws"))
    assert "jane@example.com" not in result.text
    assert "[[AEGIS:TOKEN:" in result.text
    assert "AKIAIOSFODNN7EXAMPLE" not in result.text
    assert "[REDACTED:aws_access_key]" in result.text


def test_overlapping_findings_are_not_applied_twice(tmp_path: Path) -> None:
    text = "password=SuperSecret123"
    result = sanitize(text, build_report(detect(text)), vault=_vault(tmp_path, "ws"))
    assert result.redacted_count == 1
    assert result.text.count("[REDACTED:") == 1


def test_overlap_merge_masks_strongest_and_leaves_no_part_visible(tmp_path: Path) -> None:
    from app.privacy_engine.contracts import DetectionReport, Finding

    text = "ABCDEFGHIJ"
    secret = Finding(
        category=Category.AWS_ACCESS_KEY,
        start=2,
        end=6,
        detector="t",
        confidence=0.9,
        line=1,
        match="CDEF",
    )
    reversible = Finding(
        category=Category.PERSON,
        start=4,
        end=9,
        detector="t",
        confidence=0.7,
        line=1,
        match="EFGHI",
    )
    report = DetectionReport(findings=(secret, reversible), by_category={})
    result = sanitize(text, report, vault=_vault(tmp_path, "ws"))
    # The union (2..9) is one span, masked with the secret category.
    assert result.text == "AB[REDACTED:aws_access_key]J"
    assert result.redacted_count == 1
    assert result.tokenized_count == 0


def test_connected_findings_are_masked_once(tmp_path: Path) -> None:
    from app.privacy_engine.contracts import DetectionReport, Finding

    text = "xAKIAIOSFODNN7EXAMPLEy"
    a = Finding(
        category=Category.PERSON,
        start=0,
        end=5,
        detector="t",
        confidence=0.7,
        line=1,
        match="xAKIA",
    )
    b = Finding(
        category=Category.AWS_ACCESS_KEY,
        start=1,
        end=21,
        detector="t",
        confidence=0.9,
        line=1,
        match="AKIAIOSFODNN7EXAMPLE",
    )
    report = DetectionReport(findings=(a, b), by_category={})
    result = sanitize(text, report, vault=_vault(tmp_path, "ws"))
    assert result.text == "[REDACTED:aws_access_key]y"
    assert result.redacted_count == 1


def test_touching_findings_are_kept_separate(tmp_path: Path) -> None:
    from app.privacy_engine.contracts import DetectionReport, Finding

    text = "abCDef"
    first = Finding(
        category=Category.PERSON, start=0, end=2, detector="t", confidence=0.7, line=1, match="ab"
    )
    second = Finding(
        category=Category.PERSON, start=2, end=6, detector="t", confidence=0.7, line=1, match="CDef"
    )
    report = DetectionReport(findings=(first, second), by_category={})
    result = sanitize(text, report, vault=_vault(tmp_path, "ws"))
    assert result.tokenized_count == 2


def test_overlap_ip_inside_connection_string_leaves_no_public_ip(tmp_path: Path) -> None:
    """A public IP overlapping a connection string is merged into the secret span."""
    from app.privacy_engine.contracts import DetectionReport, Finding

    text = "conn postgres://u:p@203.0.113.45:5432/db end"
    ip = "203.0.113.45"
    conn_text = "postgres://u:p@203.0.113.45:5432/db"
    conn = Finding(
        category=Category.CONNECTION_STRING,
        start=text.index(conn_text),
        end=text.index(conn_text) + len(conn_text),
        detector="t",
        confidence=0.9,
        line=1,
        match=conn_text,
    )
    public_ip = Finding(
        category=Category.IPV4_PUBLIC,
        start=text.index(ip),
        end=text.index(ip) + len(ip),
        detector="t",
        confidence=0.7,
        line=1,
        match=ip,
    )
    report = DetectionReport(findings=(conn, public_ip), by_category={})
    result = sanitize(text, report, vault=_vault(tmp_path, "ws"))
    assert ip not in result.text
    assert "[REDACTED:connection_string]" in result.text
    assert result.redacted_count == 1


def test_overlap_name_and_upi_id_is_masked_once(tmp_path: Path) -> None:
    """A name overlapping a UPI ID is merged; no part of either stays visible."""
    from app.privacy_engine.contracts import DetectionReport, Finding

    text = "pay Asha Verma@okaxis now"
    upi_text = "Verma@okaxis"
    person_text = "Asha Verma"
    person = Finding(
        category=Category.PERSON,
        start=text.index(person_text),
        end=text.index(person_text) + len(person_text),
        detector="t",
        confidence=0.7,
        line=1,
        match=person_text,
    )
    upi = Finding(
        category=Category.UPI_ID,
        start=text.index(upi_text),
        end=text.index(upi_text) + len(upi_text),
        detector="t",
        confidence=0.9,
        line=1,
        match=upi_text,
    )
    report = DetectionReport(findings=(person, upi), by_category={})
    result = sanitize(text, report, vault=_vault(tmp_path, "ws"))
    assert "Asha" not in result.text and "@okaxis" not in result.text
    # The UPI ID is the stronger (secret) category and wins the merge.
    assert "[REDACTED:upi_id]" in result.text
    assert result.redacted_count == 1


def test_overlap_secret_over_name_tail_masks_secret(tmp_path: Path) -> None:
    """A secret overlapping the tail of a name is masked with the secret category."""
    from app.privacy_engine.contracts import DetectionReport, Finding

    secret_text = "AKIAIOSFODNN7EXAMPLE"
    text = f"owner {secret_text} was seen"
    # Name span covers the first 5 characters of the secret's tail region.
    person = Finding(
        category=Category.PERSON,
        start=text.index(secret_text),
        end=text.index(secret_text) + 5,
        detector="t",
        confidence=0.7,
        line=1,
        match=secret_text[:5],
    )
    secret = Finding(
        category=Category.AWS_ACCESS_KEY,
        start=text.index(secret_text),
        end=text.index(secret_text) + len(secret_text),
        detector="t",
        confidence=0.95,
        line=1,
        match=secret_text,
    )
    report = DetectionReport(findings=(person, secret), by_category={})
    result = sanitize(text, report, vault=_vault(tmp_path, "ws"))
    assert secret_text not in result.text
    assert "[REDACTED:aws_access_key]" in result.text
    assert result.redacted_count == 1
    assert result.tokenized_count == 0


def test_tokenmap_rejects_malformed_decrypted_entries(tmp_path: Path) -> None:
    blobs = BlobStoreFactory(tmp_path / "blobs", b"K" * 32)
    store = blobs.for_workspace("ws")
    store.put("privacy:tokenmap:v1", b'{"format_version":1,"entries":[]}')
    vault = TokenVault.open("ws", blobs=blobs)
    with pytest.raises(ValueError, match="tokenmap_corrupt"):
        vault.resolve("[[AEGIS:TOKEN:" + "a" * 32 + "]]")


def test_tokenmap_tamper_fails_closed(tmp_path: Path) -> None:
    blobs = BlobStoreFactory(tmp_path / "blobs", b"K" * 32)
    vault = TokenVault.open("ws", blobs=blobs)
    vault.token_for(Category.EMAIL, "alice@example.com")
    vault.save()
    path = blobs.for_workspace("ws")._path("privacy:tokenmap:v1")
    corrupted = bytearray(path.read_bytes())
    corrupted[-1] ^= 0x01
    path.write_bytes(corrupted)
    fresh = TokenVault.open("ws", blobs=blobs)
    with pytest.raises(BlobStoreError):
        fresh.resolve("unknown")


def test_tokens_use_128_bit_suffix(tmp_path: Path) -> None:
    token = _vault(tmp_path, "ws").token_for(Category.EMAIL, "x@example.com")
    suffix = token[:-2].rsplit(":", 1)[-1]
    assert len(suffix) == 32


def test_workspace_tokenmap_updates_are_serialized(tmp_path: Path) -> None:
    from concurrent.futures import ThreadPoolExecutor

    blobs = BlobStoreFactory(tmp_path / "blobs", b"K" * 32)
    values = [f"user-{i}@example.com" for i in range(24)]

    def add(value: str) -> None:
        vault = TokenVault.open("ws", blobs=blobs)
        with vault.transaction():
            vault.token_for(Category.EMAIL, value)
            vault.save()

    with ThreadPoolExecutor(max_workers=8) as executor:
        list(executor.map(add, values))

    final = TokenVault.open("ws", blobs=blobs)
    assert final.size == len(values)
    assert all(final.resolve(final.token_for(Category.EMAIL, value)) == value for value in values)
