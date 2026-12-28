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
    assert Settings(_env_file=None).allow_in_memory_credentials is False


def test_test_mocks_are_off_by_default_and_refused_in_production() -> None:
    import pytest
    from pydantic import ValidationError

    assert Settings(_env_file=None).mock_provider is False
    assert Settings(_env_file=None).mock_embeddings is False
    with pytest.raises(ValidationError):
        Settings(_env_file=None, environment="production", mock_provider=True)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, environment="production", mock_embeddings=True)
    # Allowed for development/test.
    assert Settings(_env_file=None, environment="test", mock_provider=True).mock_provider is True
    assert (
        Settings(_env_file=None, environment="test", mock_embeddings=True).mock_embeddings
        is True
    )


def test_in_memory_credentials_are_rejected_outside_development(settings) -> None:
    import pytest
    from fastapi.testclient import TestClient

    from app.config import Settings
    from app.main import create_app

    insecure = Settings(
        environment="production",
        dev_mode=False,
        allow_in_memory_credentials=True,
        data_dir=settings.data_dir,
        _env_file=None,
    )
    with pytest.raises(RuntimeError, match="only allowed in development mode"), TestClient(
        create_app(insecure)
    ):
        pass


def test_in_memory_credentials_can_be_enabled_for_development(settings) -> None:
    from fastapi.testclient import TestClient

    from app.config import Settings
    from app.main import create_app
    from app.provider_gateway.credentials import InMemoryCredentialStore

    development = Settings(
        environment="development",
        dev_mode=True,
        allow_file_key=True,
        allow_in_memory_credentials=True,
        data_dir=settings.data_dir,
        _env_file=None,
    )
    with TestClient(create_app(development)) as client:
        assert isinstance(client.app.state.credentials, InMemoryCredentialStore)


def test_in_memory_credentials_fail_closed_when_not_enabled(settings, monkeypatch) -> None:
    import pytest
    from fastapi.testclient import TestClient

    from app.config import Settings
    from app.core.database import Database
    from app.main import create_app
    from app.provider_gateway.credentials import CredentialError

    dispose_calls = 0
    original_dispose = Database.dispose

    def tracking_dispose(database) -> None:  # type: ignore[no-untyped-def]
        nonlocal dispose_calls
        dispose_calls += 1
        original_dispose(database)

    monkeypatch.setattr(Database, "dispose", tracking_dispose)

    def unavailable_store():
        raise CredentialError("No secure credential store")

    monkeypatch.setattr("app.core.lifecycle.default_credential_store", unavailable_store)
    development = Settings(
        environment="development",
        dev_mode=True,
        allow_file_key=True,
        data_dir=settings.data_dir,
        _env_file=None,
    )
    with pytest.raises(CredentialError, match="No secure credential store"), TestClient(
        create_app(development)
    ):
        pass
    assert dispose_calls == 1, "startup failure must dispose the SQLite engine"


def test_file_key_fallback_can_be_enabled_explicitly() -> None:
    assert Settings(_env_file=None, allow_file_key=True).allow_file_key is True


def _provision_marker(directory) -> None:
    """Create the minimal provisioned marker config looks for (a manifest file)."""
    from app.local_intelligence.model_provisioning import MANIFEST_NAME

    directory.mkdir(parents=True, exist_ok=True)
    (directory / MANIFEST_NAME).write_text("{}", encoding="utf-8")


def test_effective_embedding_cache_prefers_explicit_path(tmp_path) -> None:
    explicit = tmp_path / "explicit-model"
    settings = Settings(
        _env_file=None,
        data_dir=tmp_path / "data",
        embedding_model_cache=explicit,
    )
    assert settings.effective_embedding_cache == explicit


def test_effective_embedding_cache_prefers_provisioned_data_copy(tmp_path, monkeypatch) -> None:
    data_cache = tmp_path / "data" / "models" / "fastembed"
    _provision_marker(data_cache)
    # A bundled copy also exists, but the data-directory copy must win.
    bundled = tmp_path / "meipass" / "models" / "fastembed"
    _provision_marker(bundled)
    monkeypatch.setattr("app.config.is_frozen", lambda: True)
    monkeypatch.setattr("app.config.sys._MEIPASS", str(tmp_path / "meipass"), raising=False)

    settings = Settings(_env_file=None, data_dir=tmp_path / "data")
    assert settings.effective_embedding_cache == data_cache


def test_effective_embedding_cache_uses_bundled_copy_when_frozen(tmp_path, monkeypatch) -> None:
    bundled = tmp_path / "meipass" / "models" / "fastembed"
    _provision_marker(bundled)
    monkeypatch.setattr("app.config.is_frozen", lambda: True)
    monkeypatch.setattr("app.config.sys._MEIPASS", str(tmp_path / "meipass"), raising=False)

    settings = Settings(_env_file=None, data_dir=tmp_path / "data")
    assert settings.effective_embedding_cache == bundled


def test_effective_embedding_cache_falls_back_to_data_dir(tmp_path, monkeypatch) -> None:
    # Not frozen, and nothing provisioned: return the data-directory path where
    # provisioning will write.
    monkeypatch.setattr("app.config.is_frozen", lambda: False)
    settings = Settings(_env_file=None, data_dir=tmp_path / "data")
    assert settings.effective_embedding_cache == tmp_path / "data" / "models" / "fastembed"


def test_effective_embedding_cache_ignores_unprovisioned_directories(tmp_path, monkeypatch) -> None:
    # An empty data-directory cache and a frozen-but-unprovisioned bundled cache
    # must both be ignored in favour of the data-directory path.
    monkeypatch.setattr("app.config.is_frozen", lambda: True)
    monkeypatch.setattr("app.config.sys._MEIPASS", str(tmp_path / "meipass"), raising=False)
    settings = Settings(_env_file=None, data_dir=tmp_path / "data")
    assert settings.effective_embedding_cache == tmp_path / "data" / "models" / "fastembed"
