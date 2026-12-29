"""Offline person-name detection via Presidio + spaCy (v1.2 task D4.1).

Design decisions (see ``docs/DECISIONS.md`` D19):

- **Offline.** The analyzer is built with a registry that contains *only* the
  spaCy recognizer, and only the ``PERSON`` entity is requested. Presidio's other
  recognizers (URL, email, ...) are never registered, so the ``tldextract`` code
  path that can fetch data from the network is never reached.
- **Hash-verified.** The model is loaded from a bundled snapshot whose manifest
  is verified first (:mod:`app.privacy_engine.name_model`). Loading never
  downloads: a missing or tampered snapshot raises :class:`NameDetectionUnavailable`.
- **Fail closed.** :func:`detect_names` raises rather than returning an empty
  list when name detection is enabled but the model cannot load, so callers
  refuse a preview instead of silently under-masking.
- **Lazy and warm.** The analyzer is built once per process, under a lock, and can
  be warmed in a background thread at startup so health never waits for it.
- **Second signal.** spaCy's NER misses many Indian names. Two adjacent
  capitalised words where either token is in the bundled common-name list are
  also treated as a person name (``detect_names`` does this itself; the list is
  data, not code). The list is filtered against ``data/name_stoplist.txt``
  (common words, job titles, cities and states) and a pair may not start with an
  ordinary sentence word, so "The Chennai team" is not a name.
"""

from __future__ import annotations

import re
import threading
from pathlib import Path

from app.core.exceptions import SecurityUnavailableError
from app.privacy_engine.contracts import Category, Finding
from app.privacy_engine.name_model import verify_name_model_snapshot

# Above this size a document is scanned in overlapping windows so a single very
# long input cannot exhaust memory or hit spaCy's max-length guard.
MAX_WINDOW = 100_000
WINDOW_OVERLAP = 500

# Two adjacent capitalised tokens. The Indian-name list can confirm a pair whose
# tokens spaCy's NER does not label; a token must start with a capital and be a
# plausible name word (letters and optional internal apostrophe/hyphen).
_CAPITALISED = re.compile(r"[^\W\d_][\w'’-]*", re.UNICODE)
# Initial-based names are common in South Asia. Keep the rule narrow: two or
# more uppercase initials followed by a capitalised surname, optionally preceded
# by a professional title (e.g. "Dr. A. B. Surname" or "A. B. Surname").
_INITIALS_NAME = re.compile(
    r"(?<![\w.])(?:(?:Dr|Mr|Ms|Mrs|Prof)\.\s+)?"
    r"(?:[A-Z]\.\s+){2,3}[A-Z][A-Za-z'’-]{1,48}\b"
)


class NameDetectionUnavailable(SecurityUnavailableError):
    """Name detection is enabled but the model is missing or failed verification.

    Subclasses ``SecurityUnavailableError`` so the API returns a plain 503 and the
    operation is refused (fail closed) rather than silently under-masking.
    """

    code = "name_detection_unavailable"

    def __init__(self, message: str = "Name detection is not available") -> None:
        super().__init__(message)


def _load_name_list() -> frozenset[str]:
    from app.privacy_engine.data_integrity import read_verified_lines

    lines = read_verified_lines("indian_names.txt")
    return frozenset(line.casefold() for line in lines)


def _load_stoplist() -> frozenset[str]:
    """Words that must never be a name signal on their own.

    The sourced lexicon is a broad sampled derivative and contains common English
    words, job titles, and Indian cities or states as well as personal names.
    Removing them cuts false alarms without touching real given names or
    surnames (see ``data/name_stoplist.txt``).
    """
    from app.privacy_engine.data_integrity import read_verified_lines

    lines = read_verified_lines("name_stoplist.txt")
    return frozenset(line.casefold() for line in lines)


# The name signal is the sourced lexicon minus the stoplist, so a bare "Chennai",
# "Doctor" or "See" is never treated as a person-name word. Computed lazily so a
# missing or altered data file refuses at *use* (a plain 503), not at import.
_KNOWN_NAMES_CACHE: frozenset[str] | None = None


def known_names() -> frozenset[str]:
    """Return the verified name signal, loading and caching it on first use."""
    global _KNOWN_NAMES_CACHE
    if _KNOWN_NAMES_CACHE is None:
        _KNOWN_NAMES_CACHE = _load_name_list() - _load_stoplist()
    return _KNOWN_NAMES_CACHE


def __getattr__(name: str) -> object:  # PEP 562: lazy module attribute
    if name == "_KNOWN_NAMES":
        return known_names()
    raise AttributeError(name)

# A pair whose *first* word is one of these must not be treated as a name. These
# are words that commonly start an ordinary sentence ("The Chennai team",
# "Contact the desk"), so an adjacent pair beginning with them is not a name even
# if the second word is a real name word.
_PAIR_BLOCKLIST = frozenset(
    {
        "the",
        "a",
        "an",
        "see",
        "contact",
        "email",
        "call",
        "meet",
        "please",
        "review",
        "note",
        "from",
        "to",
        "for",
        "with",
        "about",
        "at",
        "in",
        "on",
        "and",
        "or",
        "of",
        "this",
        "that",
        "these",
        "those",
    }
)


class NameDetector:
    """Wraps a Presidio analyzer restricted to the spaCy ``PERSON`` recognizer."""

    def __init__(self, model_dir: Path) -> None:
        # Verify before importing spaCy/Presidio so a bad snapshot fails fast and
        # never reaches model code.
        verify_name_model_snapshot(model_dir)
        from presidio_analyzer import AnalyzerEngine, RecognizerRegistry
        from presidio_analyzer.nlp_engine import SpacyNlpEngine
        from presidio_analyzer.predefined_recognizers import SpacyRecognizer

        nlp_engine = SpacyNlpEngine(
            models=[{"lang_code": "en", "model_name": str(model_dir)}]
        )
        nlp_engine.load()
        registry = RecognizerRegistry(supported_languages=["en"])
        registry.add_recognizer(SpacyRecognizer(supported_entities=["PERSON"]))
        self._analyzer = AnalyzerEngine(
            registry=registry,
            nlp_engine=nlp_engine,
            supported_languages=["en"],
            log_decision_process=False,
        )

    def _analyze(self, text: str) -> list[tuple[int, int]]:
        results = self._analyzer.analyze(
            text=text, language="en", entities=["PERSON"]
        )
        return [(result.start, result.end) for result in results]

    def _known_name_spans(self, text: str) -> list[tuple[int, int]]:
        """Adjacent capitalised word pairs where either word is a common name."""
        tokens = [
            (match.start(), match.end(), match.group(0))
            for match in _CAPITALISED.finditer(text)
        ]
        spans: list[tuple[int, int]] = []
        for (start, _end, word), (next_start, next_end, next_word) in zip(
            tokens, tokens[1:], strict=False
        ):
            if not word[:1].isupper() or not next_word[:1].isupper():
                continue
            # Require a single separating space so "A. B" or "A, B" is not joined.
            if text[_end:next_start] != " ":
                continue
            # A pair starting with an ordinary sentence word ("The Chennai team")
            # is not a name, even if the second word is a real name word.
            if word.casefold() in _PAIR_BLOCKLIST:
                continue
            if word.casefold() in known_names() or next_word.casefold() in known_names():
                spans.append((start, next_end))
        return spans

    def _initial_name_spans(self, text: str) -> list[tuple[int, int]]:
        """Find initial-based names like ``Dr. A. B. Surname`` and ``A. B. Surname``."""
        return [(match.start(), match.end()) for match in _INITIALS_NAME.finditer(text)]

    def find(self, text: str) -> list[Finding]:
        if not text:
            return []
        findings: list[Finding] = []
        for window_start, window in _windows(text):
            spans = set(self._analyze(window))
            spans.update(self._known_name_spans(window))
            spans.update(self._initial_name_spans(window))
            for start, end in sorted(spans):
                if end <= start:
                    continue
                absolute_start = window_start + start
                findings.append(
                    Finding(
                        category=Category.PERSON,
                        start=absolute_start,
                        end=window_start + end,
                        detector="presidio_person",
                        confidence=0.85,
                        line=text.count("\n", 0, absolute_start) + 1,
                        match=text[absolute_start : window_start + end],
                    )
                )
        return _dedupe(findings)


def _windows(text: str) -> list[tuple[int, str]]:
    if len(text) <= MAX_WINDOW:
        return [(0, text)]
    windows: list[tuple[int, str]] = []
    step = MAX_WINDOW - WINDOW_OVERLAP
    for start in range(0, len(text), step):
        windows.append((start, text[start : start + MAX_WINDOW]))
        if start + MAX_WINDOW >= len(text):
            break
    return windows


def _dedupe(findings: list[Finding]) -> list[Finding]:
    """Drop duplicate/overlapping spans, keeping the widest at each start."""
    best: dict[int, Finding] = {}
    for finding in findings:
        current = best.get(finding.start)
        if current is None or finding.end > current.end:
            best[finding.start] = finding
    return [best[start] for start in sorted(best)]


_detector: NameDetector | None = None
_detector_lock = threading.Lock()
_detector_error: str | None = None
# Safe, value-free status for the UI: "loading", "ready" or "unavailable".
_name_status: str = "idle"
_status_lock = threading.Lock()


def set_name_status(status: str) -> None:
    global _name_status
    with _status_lock:
        _name_status = status


def name_detection_status() -> str:
    """Return the current name-detector status without loading anything."""
    with _status_lock:
        if _name_status == "idle":
            return "ready" if _detector is not None else "loading"
        return _name_status


def _build(model_dir: Path) -> NameDetector:
    return NameDetector(model_dir)


def get_name_detector(model_dir: Path) -> NameDetector:
    """Return the process-wide detector, building it at most once.

    Raises :class:`NameDetectionUnavailable` if the snapshot cannot be verified
    or loaded. A previously observed failure is re-raised so a later call does
    not silently succeed with a partially initialised analyzer.
    """
    global _detector, _detector_error
    if _detector is not None:
        set_name_status("ready")
        return _detector
    with _detector_lock:
        if _detector is not None:
            set_name_status("ready")
            return _detector
        if _detector_error is not None:
            set_name_status("unavailable")
            raise NameDetectionUnavailable()
        set_name_status("loading")
        try:
            _detector = _build(model_dir)
        except Exception as exc:  # noqa: BLE001 - normalise to a safe, plain error
            _detector_error = "name_model_unavailable"
            set_name_status("unavailable")
            raise NameDetectionUnavailable() from exc
        set_name_status("ready")
        return _detector


def reset_name_detector() -> None:
    """Clear the cached detector (tests and after re-provisioning)."""
    global _detector, _detector_error
    with _detector_lock:
        _detector = None
        _detector_error = None
        set_name_status("idle")


def detect_names(text: str, model_dir: Path) -> list[Finding]:
    """Return ``PERSON`` findings for ``text`` using the bundled model.

    Raises :class:`NameDetectionUnavailable` when the model cannot be loaded, so
    callers fail closed rather than silently skipping name detection.
    """
    if not text:
        return []
    return get_name_detector(model_dir).find(text)


def warm_name_detector(model_dir: Path) -> None:
    """Best-effort warm-up for a background thread; never raises."""
    set_name_status("loading")
    try:
        get_name_detector(model_dir)
    except Exception:
        set_name_status("unavailable")
