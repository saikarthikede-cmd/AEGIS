"""Shared pytest fixtures.

Tests use real DPAPI-backed keyrings and real migrations against a temporary
data directory. No security control is mocked away.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


@pytest.fixture(scope="session")
def name_model_cache(tmp_path_factory) -> Path:
    """Provision the bundled spaCy name-model snapshot once for the session.

    Copies the installed ``en_core_web_sm`` package into a temp directory with a
    hash manifest, so name detection exercises the same verified-snapshot path a
    packaged build uses. The model is a pinned dependency (see ``pyproject.toml``);
    if it is missing this errors rather than skipping, so a broken install cannot
    silently disable name detection across the suite.
    """
    try:
        import en_core_web_sm  # type: ignore[import-not-found]
    except ImportError as exc:  # pragma: no cover - model is a v1.2 dependency
        raise RuntimeError(
            "en_core_web_sm is not installed; install project dependencies "
            "(it is pinned in pyproject.toml)"
        ) from exc

    from app.privacy_engine.name_model import provision_name_model

    source = Path(en_core_web_sm.__file__).parent / "en_core_web_sm-3.8.0"
    target = tmp_path_factory.mktemp("name-model") / "spacy"
    provision_name_model(source, target)
    return target


@pytest.fixture(autouse=True)
def _reset_name_detection() -> Iterator[None]:
    """Keep name detection off by default; the app lifespan turns it on per test.

    The detector configuration is process-wide (set at startup). Resetting it
    around every test means a direct ``detect()`` call in a unit test does not
    accidentally load spaCy, while tests that exercise the running app still get
    name detection through the lifespan.
    """
    from app.privacy_engine import detectors
    from app.privacy_engine.names import reset_name_detector

    detectors.configure_name_detection(enabled=False, model_dir=None)
    reset_name_detector()
    yield
    detectors.configure_name_detection(enabled=False, model_dir=None)
    reset_name_detector()


@pytest.fixture
def settings(tmp_path, name_model_cache: Path) -> Settings:
    return Settings(
        environment="test",
        dev_mode=False,
        data_dir=tmp_path / "data",
        operating_mode="strict_local",
        log_level="WARNING",
        name_model_cache=name_model_cache,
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
