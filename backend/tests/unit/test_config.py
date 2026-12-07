"""Unit tests for configuration defaults."""

from __future__ import annotations

from app.config import Settings


def test_strict_local_is_the_default() -> None:
    assert Settings(_env_file=None).operating_mode == "strict_local"


def test_tauri_origins_are_always_allowed() -> None:
    settings = Settings(_env_file=None, environment="production", dev_mode=False)
    assert "tauri://localhost" in settings.allowed_origins
    assert "http://tauri.localhost" in settings.allowed_origins
    assert "http://localhost:5173" not in settings.allowed_origins


def test_dev_origins_in_development() -> None:
    settings = Settings(_env_file=None, environment="development")
    assert "http://localhost:5173" in settings.allowed_origins


def test_extra_origins_are_parsed() -> None:
    settings = Settings(_env_file=None, extra_origins="https://a.example, https://b.example")
    assert "https://a.example" in settings.allowed_origins
    assert "https://b.example" in settings.allowed_origins


def test_paths_are_derived_from_data_dir(tmp_path) -> None:
    settings = Settings(_env_file=None, data_dir=tmp_path)
    assert settings.database_path == tmp_path / "aegis.db"
    assert settings.secrets_dir == tmp_path / "secrets"
    assert settings.blobs_dir == tmp_path / "blobs"


def test_non_loopback_bind_is_rejected() -> None:
    import pytest
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        Settings(_env_file=None, host="0.0.0.0")


def test_non_loopback_bind_requires_explicit_opt_in() -> None:
    settings = Settings(_env_file=None, host="0.0.0.0", allow_non_loopback_bind=True)
    assert settings.host == "0.0.0.0"


def test_file_key_fallback_is_off_by_default() -> None:
    assert Settings(_env_file=None).allow_file_key is False


def test_file_key_fallback_can_be_enabled_explicitly() -> None:
    assert Settings(_env_file=None, allow_file_key=True).allow_file_key is True
