"""Tests for source/frozen resource resolution used by packaged builds."""

from __future__ import annotations

from pathlib import Path

from app.core import paths


def test_source_resource_root_is_repository_root(monkeypatch) -> None:
    monkeypatch.setattr(paths.sys, "frozen", False, raising=False)
    assert paths.resource_root() == Path(paths.__file__).resolve().parents[3]


def test_frozen_resource_root_uses_pyinstaller_meipass(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(paths.sys, "frozen", True, raising=False)
    monkeypatch.setattr(paths.sys, "_MEIPASS", str(tmp_path), raising=False)
    assert paths.resource_root() == tmp_path


def test_frozen_resource_root_falls_back_to_executable_directory(monkeypatch, tmp_path) -> None:
    executable = tmp_path / "aegis-backend.exe"
    executable.touch()
    monkeypatch.setattr(paths.sys, "frozen", True, raising=False)
    monkeypatch.delattr(paths.sys, "_MEIPASS", raising=False)
    monkeypatch.setattr(paths.sys, "executable", str(executable), raising=False)
    assert paths.resource_root() == tmp_path
