"""Packaged-launch token behavior: the shell token is ephemeral, not persisted."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def test_shell_provided_token_is_used_without_writing_dev_token(monkeypatch, tmp_path) -> None:
    token = "packaged-launch-token-0123456789abcdef0123456789"
    monkeypatch.setenv("AEGIS_API_TOKEN", token)
    settings = Settings(
        environment="test",
        dev_mode=False,
        data_dir=tmp_path / "data",
        log_level="ERROR",
        _env_file=None,
    )
    app = create_app(settings)
    with TestClient(app) as client:
        assert app.state.api_token == token
        assert client.get("/api/v1/workspaces").status_code == 401
        assert (
            client.get("/api/v1/workspaces", headers={"X-AEGIS-Token": token}).status_code
            == 200
        )
    assert not settings.dev_token_path.exists()


def test_short_shell_token_fails_closed(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("AEGIS_API_TOKEN", "short")
    settings = Settings(
        environment="test",
        dev_mode=False,
        data_dir=tmp_path / "data",
        log_level="ERROR",
        _env_file=None,
    )
    app = create_app(settings)
    try:
        with TestClient(app):
            raise AssertionError("short shell token unexpectedly started")
    except RuntimeError as exc:
        assert "too short" in str(exc)
