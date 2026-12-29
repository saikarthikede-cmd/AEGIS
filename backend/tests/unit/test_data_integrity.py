"""v1.2 Part B3: bundled data files must fail closed."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from app.privacy_engine import data_integrity
from app.privacy_engine.data_integrity import (
    DataFileError,
    read_verified_lines,
    verify_data_file,
    write_manifest,
)


def _copy_data(tmp_path: Path) -> Path:
    source = data_integrity.DATA_DIR
    target = tmp_path / "data"
    shutil.copytree(source, target)
    return target


def test_shipped_data_files_verify() -> None:
    for name in ("indian_names.txt", "name_stoplist.txt", "upi_handles.txt"):
        assert verify_data_file(name).is_file()


def test_missing_file_is_refused(tmp_path: Path) -> None:
    target = _copy_data(tmp_path)
    (target / "upi_handles.txt").unlink()
    with pytest.raises(DataFileError):
        verify_data_file("upi_handles.txt", target)


def test_empty_file_is_refused(tmp_path: Path) -> None:
    target = _copy_data(tmp_path)
    (target / "name_stoplist.txt").write_text("", encoding="utf-8")
    with pytest.raises(DataFileError):
        verify_data_file("name_stoplist.txt", target)


def test_comment_only_list_is_refused(tmp_path: Path) -> None:
    target = _copy_data(tmp_path)
    (target / "name_stoplist.txt").write_text("# only a comment\\n", encoding="utf-8")
    write_manifest(target)
    with pytest.raises(DataFileError):
        read_verified_lines("name_stoplist.txt", target)


def test_changed_file_is_refused(tmp_path: Path) -> None:
    target = _copy_data(tmp_path)
    (target / "indian_names.txt").write_text("someone\n", encoding="utf-8")
    with pytest.raises(DataFileError):
        verify_data_file("indian_names.txt", target)


def test_missing_manifest_is_refused(tmp_path: Path) -> None:
    target = _copy_data(tmp_path)
    (target / data_integrity.MANIFEST_NAME).unlink()
    with pytest.raises(DataFileError):
        verify_data_file("indian_names.txt", target)


def test_invalid_manifest_is_refused(tmp_path: Path) -> None:
    target = _copy_data(tmp_path)
    (target / data_integrity.MANIFEST_NAME).write_text("not json", encoding="utf-8")
    with pytest.raises(DataFileError):
        verify_data_file("indian_names.txt", target)


def test_manifest_records_every_file(tmp_path: Path) -> None:
    target = _copy_data(tmp_path)
    manifest = json.loads((target / data_integrity.MANIFEST_NAME).read_text(encoding="utf-8"))
    assert set(manifest["files"]) == {
        "indian_names.txt",
        "name_stoplist.txt",
        "upi_handles.txt",
    }


def test_write_manifest_round_trips(tmp_path: Path) -> None:
    target = _copy_data(tmp_path)
    (target / data_integrity.MANIFEST_NAME).unlink()
    write_manifest(target)
    for name in ("indian_names.txt", "name_stoplist.txt", "upi_handles.txt"):
        assert read_verified_lines(name, target)


def test_names_module_refuses_when_data_changed(tmp_path: Path, monkeypatch) -> None:
    """A changed lexicon must make name detection raise, not silently under-mask."""
    from app.privacy_engine import names

    target = _copy_data(tmp_path)
    (target / "indian_names.txt").write_text("changed\n", encoding="utf-8")
    monkeypatch.setattr(data_integrity, "DATA_DIR", target)
    monkeypatch.setattr(names, "_KNOWN_NAMES_CACHE", None)
    with pytest.raises(DataFileError):
        names.known_names()
    monkeypatch.setattr(names, "_KNOWN_NAMES_CACHE", None)


def test_detectors_refuse_when_upi_list_changed(tmp_path: Path, monkeypatch) -> None:
    from app.privacy_engine import detectors

    target = _copy_data(tmp_path)
    (target / "upi_handles.txt").write_text("changed\n", encoding="utf-8")
    monkeypatch.setattr(data_integrity, "DATA_DIR", target)
    monkeypatch.setattr(detectors, "_KNOWN_UPI_HANDLES_CACHE", None)
    with pytest.raises(DataFileError):
        detectors._known_upi_handles()
    monkeypatch.setattr(detectors, "_KNOWN_UPI_HANDLES_CACHE", None)


def test_detect_refuses_when_any_mandatory_data_file_is_missing(
    tmp_path: Path, monkeypatch
) -> None:
    from app.privacy_engine import detectors

    target = _copy_data(tmp_path)
    (target / "upi_handles.txt").unlink()
    monkeypatch.setattr(data_integrity, "DATA_DIR", target)
    with pytest.raises(DataFileError):
        detectors.detect("ordinary synthetic text")


def test_detect_empty_text_still_refuses_when_data_file_missing(
    tmp_path: Path, monkeypatch
) -> None:
    from app.privacy_engine import detectors

    target = _copy_data(tmp_path)
    (target / "indian_names.txt").unlink()
    monkeypatch.setattr(data_integrity, "DATA_DIR", target)
    with pytest.raises(DataFileError):
        detectors.detect("")
