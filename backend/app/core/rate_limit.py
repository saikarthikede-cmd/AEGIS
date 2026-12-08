"""In-process rate limiting for the local API.

The backend is loopback-only and single-user, so this is not an internet-facing
throttle. Its purpose is to stop a runaway UI loop, a stuck client, or an
accidental request storm from monopolising the single SQLite writer, and to give
a deterministic ``429`` instead of unbounded queueing. It is deliberately
dependency-free (no Redis, no external store) and per-process, matching AEGIS's
single-process design.

Algorithm: a sliding window over a monotonic clock, keyed by client identity
(token fingerprint when present, else peer address). Two windows are enforced:
one for all requests and a stricter one for mutating methods.
"""

from __future__ import annotations

import hashlib
import hmac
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

    def allow(self, key: str, now: float | None = None) -> tuple[bool, float]:
        """Record a hit for ``key``. Returns ``(allowed, retry_after_seconds)``."""
        moment = time.monotonic() if now is None else now
        cutoff = moment - self._window
        with self._lock:
            bucket = self._events[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= self._limit:
                retry_after = max(0.0, bucket[0] - cutoff)
                return False, retry_after
            bucket.append(moment)
            return True, 0.0


class RateLimiter:
    """Combined all-request and write-request limits keyed by client identity."""

    def __init__(
        self,
        *,
        per_minute: int,
        writes_per_minute: int,
        secret: bytes = b"aegis-rate-limit",
    ) -> None:
        self._all = SlidingWindowLimiter(per_minute)
        self._writes = SlidingWindowLimiter(writes_per_minute)
        self._secret = secret

    def client_key(self, token: str | None, peer: str | None) -> str:
        # Fingerprint the token so raw credentials never live in the limiter map.
        if token:
            return hmac.new(self._secret, token.encode("utf-8"), hashlib.sha256).hexdigest()
        return f"peer:{peer or 'unknown'}"

    def check(self, key: str, method: str) -> tuple[bool, float]:
        allowed, retry_after = self._all.allow(key)
        if not allowed:
            return False, retry_after
        if method.upper() in _WRITE_METHODS:
            return self._writes.allow(f"write:{key}")
        return True, 0.0

    def reset(self) -> None:
        with self._all._lock:  # noqa: SLF001 - same module owns both
            self._all._events.clear()
        with self._writes._lock:  # noqa: SLF001
            self._writes._events.clear()
