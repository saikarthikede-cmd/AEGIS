"""Tests for the in-process rate limiter and its API wiring."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.config import Settings
from app.core.rate_limit import RateLimiter, SlidingWindowLimiter
from app.main import create_app


def test_sliding_window_limits_and_recovers() -> None:
    limiter = SlidingWindowLimiter(limit=3, window_seconds=10.0)
    for _ in range(3):
        allowed, _ = limiter.allow("k", now=100.0)
        assert allowed
    denied, retry_after = limiter.allow("k", now=100.0)
    assert not denied
    assert retry_after >= 0.0
    # After the window passes the key is allowed again.
    allowed, _ = limiter.allow("k", now=111.0)
    assert allowed


def test_rate_limiter_fingerprints_token(monkeypatch) -> None:
    limiter = RateLimiter(per_minute=10, writes_per_minute=5)
    key_a = limiter.client_key("secret-token-value", "127.0.0.1")
    key_b = limiter.client_key("secret-token-value", "127.0.0.1")
    key_c = limiter.client_key("other-token-value", "127.0.0.1")
    assert key_a == key_b
    assert key_a != key_c
    # The raw token must never appear in the key map.
    assert "secret-token-value" not in key_a


def _small_limit_app(tmp_path) -> TestClient:
    settings = Settings(
        environment="test",
        dev_mode=False,
        data_dir=tmp_path / "data",
        log_level="ERROR",
        rate_limit_per_minute=100,
        rate_limit_writes_per_minute=3,
        _env_file=None,
    )
    return create_app(settings)


def test_api_returns_429_when_write_limit_exceeded(tmp_path) -> None:
    app = _small_limit_app(tmp_path)
    with TestClient(app) as client:
        client.headers.update({"X-AEGIS-Token": app.state.api_token})
        statuses = [
            client.post("/api/v1/workspaces", json={"name": f"ws-{i}"}).status_code
            for i in range(6)
        ]
    assert 429 in statuses, statuses
    # The first few writes succeed before the limit trips.
    assert statuses[0] == 201


def test_health_is_exempt_from_rate_limiting(tmp_path) -> None:
    app = _small_limit_app(tmp_path)
    with TestClient(app) as client:
        statuses = [client.get("/api/v1/health").status_code for _ in range(150)]
    assert all(status == 200 for status in statuses)
