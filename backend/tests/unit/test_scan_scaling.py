"""Doubling the input must roughly double the scan time.

Each case repeats a fragment that makes one rule report many findings, which is
where quadratic bookkeeping shows. Only the ratio between two sizes is checked,
so a slow machine does not fail: linear work gives about 2, quadratic about 4.
The best of several runs is used to ignore pauses on a busy machine.
"""

from __future__ import annotations

import time

import pytest

from app.privacy_engine.detectors import detect

_SMALL = 60_000


def _best_time(unit: str, size: int) -> float:
    text = (unit * (size // len(unit) + 1))[:size]
    times = []
    for _ in range(3):
        started = time.perf_counter()
        detect(text)
        times.append(time.perf_counter() - started)
    return min(times)


@pytest.mark.parametrize(
    "unit",
    [
        "password=abcd;",
        "password='",
        'password = "two words here" ',
        "key=sk-proj-abcdefghij0123456789~x ",
        "curl -u a:Zq9xx1 ",
        "mysql -pZq9xx1 ",
        "ftp://a:Zq9xx1@h ",
        "account 123456789012 ",
        "HDFC0001234 445566778899 ",
        "pwd a1!b2@c3 ",
        "password: ******** ",
        "my password\nZq9!xx1\n",
    ],
)
def test_scan_time_grows_in_step_with_the_input(unit: str) -> None:
    detect("warm up")
    small = _best_time(unit, _SMALL)
    large = _best_time(unit, _SMALL * 2)
    # The added floor keeps timer noise on very fast cases from counting.
    assert large <= small * 3.0 + 0.05, f"{small:.3f}s -> {large:.3f}s"
