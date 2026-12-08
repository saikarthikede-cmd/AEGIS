"""In-process rate limiting for the local API.

The backend is loopback-only and single-user, so this is not an internet-facing
throttle. Its purpose is to stop a runaway UI loop, a stuck client, or an
accidental request storm from monopolising the single SQLite writer, and to give
a deterministic ``429`` instead of unbounded queueing. It is deliberately
dependency-free (no Redis, no external store) and per-process, matching AEGIS's
single-process design.

Algorithm: a sliding window over a monotonic clock, keyed by the client peer
address (stable for the supported loopback-only deployment). Two windows are
enforced: one for all requests and a stricter one for mutating methods.
"""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

_WRITE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


class SlidingWindowLimiter:
    """Thread-safe sliding-window counter."""

    def __init__(self, limit: int, window_seconds: float = 60.0) -> None:
        self._limit = limit
        self._window = window_seconds
        self._events: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()
        self._last_sweep = 0.0
        self._max_keys = 4096

    def _sweep_stale(self, cutoff: float, now: float) -> None:
        """Bound memory if callers reach the process through many peer addresses."""
        if len(self._events) <= self._max_keys or now - self._last_sweep < 5.0:
            return
        stale = [key for key, bucket in self._events.items() if not bucket or bucket[-1] <= cutoff]
        for key in stale:
            self._events.pop(key, None)
        self._last_sweep = now

    def allow(self, key: str, now: float | None = None) -> tuple[bool, float]:
        """Record a hit for ``key``. Returns ``(allowed, retry_after_seconds)``."""
        moment = time.monotonic() if now is None else now
        cutoff = moment - self._window
        with self._lock:
            self._sweep_stale(cutoff, moment)
            bucket = self._events[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= self._limit:
                retry_after = max(0.0, bucket[0] - cutoff)
                return False, retry_after
            bucket.append(moment)
            return True, 0.0


class RateLimiter:
    """Combined all-request and write-request limits keyed by peer address."""

    def __init__(self, *, per_minute: int, writes_per_minute: int) -> None:
        self._all = SlidingWindowLimiter(per_minute)
        self._writes = SlidingWindowLimiter(writes_per_minute)
        self._writes_enabled = writes_per_minute > 0

    def client_key(self, peer: str | None) -> str:
        # On the supported loopback-only single-user backend, peer address is the
        # stable identity. Do not key on the presented token: unauthenticated
        # callers can rotate bogus tokens to evade limits and grow the key map.
        return f"peer:{peer or 'unknown'}"

    def check(self, key: str, method: str) -> tuple[bool, float]:
        allowed, retry_after = self._all.allow(key)
        if not allowed:
            return False, retry_after
        if method.upper() in _WRITE_METHODS and self._writes_enabled:
            return self._writes.allow(f"write:{key}")
        return True, 0.0

    def reset(self) -> None:
        with self._all._lock:  # noqa: SLF001 - same module owns both
            self._all._events.clear()
        with self._writes._lock:  # noqa: SLF001
            self._writes._events.clear()
