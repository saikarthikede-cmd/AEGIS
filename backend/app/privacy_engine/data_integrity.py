"""Integrity checks for the bundled privacy data files (v1.2 Part B3).

The Indian-name lexicon, the name stoplist and the UPI handle list are read from
disk at import time. Earlier installers shipped without the name list and nothing
reported it, so a missing or changed file silently reduced masking. This module
pins each file's size and SHA-256 in a manifest and verifies it before the file is
used. A missing, empty or altered file raises :class:`DataFileError`, and callers
refuse rather than continue with less masking.

This module performs no network I/O and imports no detector code.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from app.core.exceptions import SecurityUnavailableError

MANIFEST_NAME = "aegis-data-manifest.json"
MANIFEST_VERSION = 1
DATA_DIR = Path(__file__).with_name("data")


class DataFileError(SecurityUnavailableError):
    """A bundled data file is missing, empty, malformed or changed.

    Subclasses ``SecurityUnavailableError`` so the API returns a plain 503 and the
    operation is refused (fail closed) rather than continuing with less masking.
    """

    code = "privacy_data_unavailable"

    def __init__(self, message: str = "privacy_data_unavailable") -> None:
        super().__init__("Privacy data files are unavailable or failed verification")
        self.detail = message


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _manifest_path(data_dir: Path) -> Path:
    return data_dir / MANIFEST_NAME


def load_manifest(data_dir: Path | None = None) -> dict:
    directory = data_dir if data_dir is not None else DATA_DIR
    path = _manifest_path(directory)
    if not path.is_file():
        raise DataFileError("privacy_data_manifest_missing")
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise DataFileError("privacy_data_manifest_invalid") from exc
    if not isinstance(manifest, dict) or manifest.get("format_version") != MANIFEST_VERSION:
        raise DataFileError("privacy_data_manifest_invalid")
    if not isinstance(manifest.get("files"), dict) or not manifest["files"]:
        raise DataFileError("privacy_data_manifest_invalid")
    return manifest


def write_manifest(data_dir: Path | None = None) -> Path:
    """(Re)build the manifest from the files currently on disk (build tooling)."""
    directory = data_dir if data_dir is not None else DATA_DIR
    files: dict[str, dict[str, int | str]] = {}
    for path in sorted(directory.iterdir()):
        if path.is_file() and path.name != MANIFEST_NAME and not path.is_symlink():
            files[path.name] = {"size": path.stat().st_size, "sha256": _sha256(path)}
    manifest = {"format_version": MANIFEST_VERSION, "files": files}
    target = _manifest_path(directory)
    target.write_text(json.dumps(manifest, sort_keys=True, indent=2), encoding="utf-8")
    return target


def verify_data_file(name: str, data_dir: Path | None = None) -> Path:
    """Verify one data file against the manifest and return its path.

    Raises :class:`DataFileError` when the manifest is missing/invalid, the file is
    absent, empty, or its size or SHA-256 does not match the pinned value.
    """
    directory = data_dir if data_dir is not None else DATA_DIR
    manifest = load_manifest(directory)
    record = manifest["files"].get(name)
    if not isinstance(record, dict):
        raise DataFileError(f"privacy_data_not_pinned:{name}")
    path = directory / name
    if not path.is_file() or path.is_symlink():
        raise DataFileError(f"privacy_data_missing:{name}")
    if path.stat().st_size == 0:
        raise DataFileError(f"privacy_data_empty:{name}")
    if path.stat().st_size != record.get("size") or _sha256(path) != record.get("sha256"):
        raise DataFileError(f"privacy_data_changed:{name}")
    return path


def verify_all_data_files(data_dir: Path | None = None) -> None:
    """Verify every required privacy data file before any detection operation."""
    for name in ("indian_names.txt", "name_stoplist.txt", "upi_handles.txt"):
        read_verified_lines(name, data_dir)


def read_verified_lines(name: str, data_dir: Path | None = None) -> list[str]:
    """Return the non-comment, non-empty lines of a verified data file."""
    path = verify_data_file(name, data_dir)
    lines = path.read_text(encoding="utf-8").splitlines()
    values = [line.strip() for line in lines if line.strip() and not line.lstrip().startswith("#")]
    if not values:
        raise DataFileError(f"privacy_data_empty:{name}")
    return values
