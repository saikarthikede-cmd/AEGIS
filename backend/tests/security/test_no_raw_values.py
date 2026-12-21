"""Security regression: a full flow leaves no raw planted value on disk or in logs.

Wraps ``scripts/verify_no_raw_values.py`` so the same check runs in CI. It drives
the real backend with a mock embedder and made-up secrets, then asserts that none
of the planted values (or a distinctive run of raw document prose) appears in the
log output, the SQLite file, the encrypted blob directory, or the audit rows.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

pytestmark = pytest.mark.security


def test_scanner_self_test_flags_a_planted_value() -> None:
    """The scanner must not be able to 'pass' by finding nothing."""
    import verify_no_raw_values  # noqa: PLC0415 - path is set up above

    assert verify_no_raw_values.self_test() == []


def test_full_flow_leaves_no_raw_values(tmp_path) -> None:
    import verify_no_raw_values  # noqa: PLC0415 - path is set up above

    result = verify_no_raw_values.run_flow_and_scan(tmp_path / "data")
    assert result.ok, f"raw values leaked: {result.leaks}"
