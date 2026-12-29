"""Unit tests for offline, hash-verified name detection (v1.2 task D4.1)."""

from __future__ import annotations

import socket
from pathlib import Path
from unittest.mock import patch

import pytest

from app.privacy_engine import names
from app.privacy_engine.contracts import Category
from app.privacy_engine.name_model import (
    MANIFEST_NAME,
    NameModelError,
    provision_name_model,
    verify_name_model_snapshot,
)


def _provision(tmp_path: Path) -> Path:
    import en_core_web_md  # type: ignore[import-not-found]

    source = Path(en_core_web_md.__file__).parent / "en_core_web_md-3.8.0"
    target = tmp_path / "spacy"
    provision_name_model(source, target)
    return target


def test_snapshot_verifies_after_provisioning(tmp_path: Path) -> None:
    target = _provision(tmp_path)
    assert (target / MANIFEST_NAME).is_file()
    verify_name_model_snapshot(target)  # does not raise


def test_missing_snapshot_fails_closed(tmp_path: Path) -> None:
    with pytest.raises(NameModelError):
        verify_name_model_snapshot(tmp_path / "absent")


def test_tampered_file_fails_verification(tmp_path: Path) -> None:
    target = _provision(tmp_path)
    victim = target / "meta.json"
    victim.write_text("{}", encoding="utf-8")
    with pytest.raises(NameModelError):
        verify_name_model_snapshot(target)


def test_extra_file_fails_verification(tmp_path: Path) -> None:
    target = _provision(tmp_path)
    (target / "sneaky.bin").write_bytes(b"x")
    with pytest.raises(NameModelError):
        verify_name_model_snapshot(target)


@pytest.mark.parametrize(
    "text,name",
    [
        ("The review was assigned to Asha Verma for a synthetic test.", "Asha Verma"),
        ("Escalate outages to Farhan Qureshi.", "Farhan Qureshi"),
        ("Please send the report to Rohit Iyer before Friday.", "Rohit Iyer"),
        # Common names confirmed by the bundled list when spaCy's NER misses them.
        ("The review was signed off by Anjali Mehta.", "Anjali Mehta"),
        ("Escalate to Ravi Nair immediately.", "Ravi Nair"),
        ("The panel included Kavya Menon and Priya Sharma.", "Kavya Menon"),
    ],
)
def test_detect_names_finds_person(tmp_path: Path, text: str, name: str) -> None:
    model = _provision(tmp_path)
    findings = [f for f in names.detect_names(text, model) if f.category is Category.PERSON]
    assert any(f.match == name for f in findings), [f.match for f in findings]


def test_detect_names_handles_initials(tmp_path: Path) -> None:
    model = _provision(tmp_path)
    for text, expected in (
        ("Dr. A. B. Surname reviewed the document.", "Dr. A. B. Surname"),
        ("A. B. Surname approved the change.", "A. B. Surname"),
        ("Dr. A. B. C. Surname signed the form.", "Dr. A. B. C. Surname"),
    ):
        findings = names.detect_names(text, model)
        assert any(f.match == expected for f in findings), [(f.match) for f in findings]


def test_common_name_list_is_the_second_signal(tmp_path: Path, monkeypatch) -> None:
    """A capitalised pair with a listed name is a person even without spaCy NER."""
    model = _provision(tmp_path)
    detector = names.get_name_detector(model)
    # Force the NER to return nothing so only the bundled list can match.
    monkeypatch.setattr(detector, "_analyze", lambda text: [])
    findings = detector.find("Escalate to Ravi Nair today.")
    assert [f.match for f in findings] == ["Ravi Nair"]


@pytest.mark.parametrize(
    "text",
    [
        "The Chennai team owns the payments service.",
        "See the attached document for the full details.",
        "Contact the help desk if the build fails.",
        "The Delhi branch reports higher revenue.",
        "The Tamil language pack needs a review.",
        "Meet me at the office on Road Number Five.",
        "Our manager approved the change request.",
        "The doctor signed the medical leave form.",
        "The specialist will review the case today.",
        "Data analysis is a core skill for this role.",
        "The Punjab and Tripura teams share a calendar.",
    ],
)
def test_common_words_titles_cities_and_states_are_not_names(
    tmp_path: Path, text: str
) -> None:
    """Common English words, job titles, cities and states are not name signals.

    The sourced lexicon is a broad sampled derivative, so these tokens must be
    filtered out and a pair may not start with an ordinary sentence word.
    """
    model = _provision(tmp_path)
    detector = names.get_name_detector(model)
    # Isolate the bundled-list signal: the NER would otherwise be the judge here.
    with patch.object(detector, "_analyze", lambda _text: []):
        findings = detector.find(text)
    assert findings == [], [f.match for f in findings]


def test_person_pairs_still_match_with_list_signal(tmp_path: Path, monkeypatch) -> None:
    """Filtering must not remove real given-name/surname pairs from the signal."""
    model = _provision(tmp_path)
    detector = names.get_name_detector(model)
    monkeypatch.setattr(detector, "_analyze", lambda text: [])
    for text, expected in (
        ("Assigned to Asha Verma today.", "Asha Verma"),
        ("Ping Kavya Menon when green.", "Kavya Menon"),
        ("Thanks to Rohit Iyer for the fix.", "Rohit Iyer"),
    ):
        findings = detector.find(text)
        assert any(f.match == expected for f in findings), (text, [f.match for f in findings])


def test_detect_names_uses_only_person_recognizer(tmp_path: Path) -> None:
    """The registry must contain only the spaCy recognizer (no tldextract path)."""
    model = _provision(tmp_path)
    detector = names.get_name_detector(model)
    recognizer_names = [r.name for r in detector._analyzer.registry.recognizers]
    assert recognizer_names == ["SpacyRecognizer"]


def test_detect_names_makes_no_network_calls(tmp_path: Path, monkeypatch) -> None:
    """Detection must work with sockets blocked (offline guarantee)."""
    model = _provision(tmp_path)
    names.reset_name_detector()

    def _blocked(*args, **kwargs):  # noqa: ANN002, ANN003
        raise AssertionError("network access attempted during name detection")

    monkeypatch.setattr(socket, "socket", _blocked)
    monkeypatch.setattr(socket, "create_connection", _blocked)
    monkeypatch.setattr(socket, "getaddrinfo", _blocked)

    findings = names.detect_names("Escalate to Asha Verma now.", model)
    assert any(f.match == "Asha Verma" for f in findings)


def test_name_status_is_loading_then_ready(tmp_path: Path, monkeypatch) -> None:
    names.reset_name_detector()
    assert names.name_detection_status() == "loading"
    fake = object()
    monkeypatch.setattr(names, "_build", lambda _path: fake)
    assert names.get_name_detector(tmp_path) is fake
    assert names.name_detection_status() == "ready"


def test_name_status_becomes_unavailable_on_load_failure(tmp_path: Path, monkeypatch) -> None:
    names.reset_name_detector()

    def fail(_path: Path):
        raise OSError("synthetic failure")

    monkeypatch.setattr(names, "_build", fail)
    with pytest.raises(names.NameDetectionUnavailable):
        names.get_name_detector(tmp_path)
    assert names.name_detection_status() == "unavailable"
    names.reset_name_detector()


def test_detect_names_fails_closed_when_model_missing(tmp_path: Path) -> None:
    names.reset_name_detector()
    with pytest.raises(names.NameDetectionUnavailable):
        names.detect_names("Asha Verma is here.", tmp_path / "missing")


def test_detector_is_cached_per_process(tmp_path: Path) -> None:
    model = _provision(tmp_path)
    names.reset_name_detector()
    first = names.get_name_detector(model)
    second = names.get_name_detector(model)
    assert first is second


def test_long_text_is_scanned_in_windows(tmp_path: Path) -> None:
    model = _provision(tmp_path)
    names.reset_name_detector()
    filler = "The service processes records locally without network access. "
    text = filler * 2500  # ~150 KB, over the 100 KB window size
    assert len(text) > names.MAX_WINDOW
    findings = names.detect_names(text, model)
    # A name placed near the end of a long document is still found.
    tail = text + " Escalate to Asha Verma now."
    assert any(f.match == "Asha Verma" for f in names.detect_names(tail, model))
    assert findings == []  # no names in the filler text
