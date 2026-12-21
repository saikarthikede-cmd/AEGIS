"""One version number across every manifest (A1.4)."""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from app.config import Settings
from app.version import __version__, build_commit

REPO_ROOT = Path(__file__).resolve().parents[3]


def _pyproject_version() -> str:
    text = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    match = re.search(r'(?m)^version\s*=\s*"([^"]+)"', text)
    assert match is not None, "version not found in pyproject.toml"
    return match.group(1)


def _package_json_version() -> str:
    data = json.loads((REPO_ROOT / "frontend" / "package.json").read_text(encoding="utf-8"))
    return str(data["version"])


def _package_lock_version() -> str:
    data = json.loads((REPO_ROOT / "frontend" / "package-lock.json").read_text(encoding="utf-8"))
    return str(data["version"])


def _package_lock_root_version() -> str:
    data = json.loads((REPO_ROOT / "frontend" / "package-lock.json").read_text(encoding="utf-8"))
    return str(data["packages"][""]["version"])


def _cargo_toml_version() -> str:
    text = (REPO_ROOT / "frontend" / "src-tauri" / "Cargo.toml").read_text(encoding="utf-8")
    match = re.search(r'(?m)^version\s*=\s*"([^"]+)"', text)
    assert match is not None, "version not found in Cargo.toml"
    return match.group(1)


def _tauri_conf_version() -> str:
    data = json.loads(
        (REPO_ROOT / "frontend" / "src-tauri" / "tauri.conf.json").read_text(encoding="utf-8")
    )
    return str(data["version"])


def _cargo_lock_aegis_version() -> str:
    text = (REPO_ROOT / "frontend" / "src-tauri" / "Cargo.lock").read_text(encoding="utf-8")
    match = re.search(r'name = "aegis"\nversion = "([^"]+)"', text)
    assert match is not None, "aegis package not found in Cargo.lock"
    return match.group(1)


@pytest.mark.parametrize(
    "read_version",
    [
        _pyproject_version,
        _package_json_version,
        _package_lock_version,
        _package_lock_root_version,
        _cargo_toml_version,
        _tauri_conf_version,
        _cargo_lock_aegis_version,
    ],
)
def test_version_matches_single_source(read_version) -> None:
    assert read_version() == __version__


def test_health_reports_the_same_version(client) -> None:
    body = client.get("/api/v1/health").json()
    assert body["version"] == __version__
    assert body["commit"] == build_commit()


def test_packaged_build_identity_environment_is_used(settings, monkeypatch) -> None:
    monkeypatch.setenv("AEGIS_BUILD_VERSION", "1.1.0")
    monkeypatch.setenv("AEGIS_BUILD_COMMIT", "build-commit-test")
    build_commit.cache_clear()
    try:
        packaged = Settings(
            environment="production",
            dev_mode=False,
            data_dir=settings.data_dir,
            _env_file=None,
        )
        assert packaged.version == "1.1.0"
        assert build_commit() == "build-commit-test"
    finally:
        build_commit.cache_clear()


def test_build_commit_is_non_empty() -> None:
    assert build_commit()
