"""Shared pytest fixtures.

Tests use real DPAPI-backed keyrings and real migrations against a temporary
data directory. No security control is mocked away.
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


@pytest.fixture
def settings(tmp_path) -> Settings:
    return Settings(
        environment="test",
        dev_mode=False,
        data_dir=tmp_path / "data",
        operating_mode="strict_local",
        log_level="WARNING",
        _env_file=None,
    )


@pytest.fixture
def app(settings: Settings):
    return create_app(settings)


@pytest.fixture
def client(app) -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        test_client.headers.update({"X-AEGIS-Token": app.state.api_token})
        yield test_client


@pytest.fixture
def auth_headers(app) -> dict[str, str]:
    return {"X-AEGIS-Token": app.state.api_token}


@pytest.fixture
def workspace(client: TestClient) -> dict:
    response = client.post("/api/v1/workspaces", json={"name": "Test Workspace"})
    assert response.status_code == 201, response.text
    return response.json()
