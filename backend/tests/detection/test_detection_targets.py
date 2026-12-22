"""Detection-quality gate (v1.2 task D1 / targets D9).

Fails the build when detection drops below the owner's targets. The visible
sample set is necessary, not sufficient: the owner's reviewer scores a held-out
set separately, so these thresholds are a floor, never a guarantee.

Person-name recall comes from the offline Presidio/spaCy detector (task D4). The
scorer enables it with a provisioned model snapshot so the person target is
measured against the real name detector.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.privacy_engine.company_terms import set_company_terms
from app.privacy_engine.detectors import configure_name_detection, detect

SAMPLES_PATH = Path(__file__).resolve().parent / "data" / "detection_samples.json"

# Kinds that must all be caught (target 100%).
_MUST_BE_TOTAL = {
    "password",
    "api_key",
    "connection_string",
    "card",
    "aadhaar",
    "pan",
    "bank",
    "upi",
}
# Everything else except person and clean (target 95%).
_OTHER_KINDS = {"gstin", "ifsc", "indian_mobile", "public_ip", "private_ip", "email"}


def _score(name_model_cache: Path) -> tuple[dict[str, list[int]], list[str], list[str]]:
    payload = json.loads(SAMPLES_PATH.read_text(encoding="utf-8"))
    samples = payload["samples"]
    set_company_terms(payload.get("company_terms", []))
    configure_name_detection(enabled=True, model_dir=name_model_cache)

    totals: dict[str, list[int]] = {}
    missed: list[str] = []
    noisy: list[str] = []
    for sample in samples:
        text = sample["text"]
        hidden = [False] * len(text)
        findings = detect(text)
        for finding in findings:
            for index in range(finding.start, finding.end):
                hidden[index] = True
        if sample["kind"] == "clean" and findings:
            noisy.append(sample["id"])
        for value in sample["must_mask"]:
            start = text.index(value)
            ok = all(hidden[start + i] for i, c in enumerate(value) if c.isalnum())
            caught, total = totals.get(sample["kind"], [0, 0])
            totals[sample["kind"]] = [caught + int(ok), total + 1]
            if not ok:
                missed.append(sample["id"])
    return totals, missed, noisy


def _ratio(totals: dict[str, list[int]], kinds: set[str]) -> tuple[int, int]:
    caught = sum(totals.get(k, [0, 0])[0] for k in kinds)
    total = sum(totals.get(k, [0, 0])[1] for k in kinds)
    return caught, total


@pytest.fixture(scope="module")
def scored(name_model_cache) -> tuple[dict[str, list[int]], list[str], list[str]]:
    return _score(name_model_cache)


def test_must_total_kinds_are_all_caught(scored) -> None:
    totals, missed, _ = scored
    caught, total = _ratio(totals, _MUST_BE_TOTAL)
    assert caught == total, f"missed: {sorted(set(missed))}"


def test_company_terms_are_all_caught(scored) -> None:
    totals, _, _ = scored
    caught, total = _ratio(totals, {"company_term"})
    assert total > 0 and caught == total


def test_other_kinds_at_least_95_percent(scored) -> None:
    totals, _, _ = scored
    caught, total = _ratio(totals, _OTHER_KINDS)
    assert total > 0 and caught / total >= 0.95


def test_clean_samples_are_not_wrongly_flagged(scored) -> None:
    _, _, noisy = scored
    assert len(noisy) <= 2, f"too many clean samples flagged: {noisy}"
    # None of the owner's original six clean samples may be flagged.
    original = {f"clean-{i}" for i in range(1, 7)}
    assert original.isdisjoint(noisy), f"regression on original clean samples: {noisy}"


def test_person_names_at_least_90_percent(scored) -> None:
    """Person recall comes from the offline Presidio/spaCy detector (D4.1)."""
    totals, missed, _ = scored
    caught, total = _ratio(totals, {"person"})
    assert total > 0 and caught / total >= 0.90, f"missed: {sorted(set(missed))}"
