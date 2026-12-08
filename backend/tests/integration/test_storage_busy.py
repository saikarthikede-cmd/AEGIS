"""Regression tests for transient SQLite write-lock handling.

The API must map a genuine single-writer lock timeout to a retryable 503 with a
stable code, never a generic 500 or a leaked traceback.
"""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.config import Settings
from app.main import create_app


def _app(tmp_path):
    settings = Settings(
        environment="test",
        dev_mode=False,
        data_dir=tmp_path / "data",
        log_level="ERROR",
        _env_file=None,
    )
    return create_app(settings)


def test_sqlite_lock_timeout_maps_to_retryable_503(tmp_path) -> None:
    app = _app(tmp_path)

    @app.get("/api/v1/_test/lock")
    def _raise_lock() -> None:
        raise OperationalError(
            "SELECT 1", {}, Exception("database is locked")
        )

    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/api/v1/_test/lock")
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "storage_busy"


def test_non_lock_operational_error_is_internal_error(tmp_path) -> None:
    app = _app(tmp_path)

    @app.get("/api/v1/_test/broken")
    def _raise_broken() -> None:
        raise OperationalError("SELECT 1", {}, Exception("no such table: nope"))

    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/api/v1/_test/broken")
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"
