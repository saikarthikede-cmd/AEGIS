"""Hash-pinned snapshot handling for the bundled spaCy name model (v1.2 D4).

The spaCy English model is *not* downloaded at runtime. It is copied from the
installed package into a snapshot directory at build time (see
``scripts/build_backend.ps1``), together with a manifest of every file's size and
SHA-256. Runtime loading verifies the manifest first, exactly as the embedding
model does, so a tampered or partial model is refused rather than loaded.

This module performs no network I/O and imports no spaCy/Presidio code.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

NAME_MODEL_PACKAGE = "en_core_web_sm"
NAME_MODEL_VERSION = "3.8.0"
MANIFEST_NAME = "aegis-name-model-manifest.json"
MANIFEST_VERSION = 1


class NameModelError(Exception):
    """The name-model snapshot is missing, malformed or failed verification."""


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _relative_files(root: Path) -> list[str]:
    return sorted(
        path.relative_to(root).as_posix()
        for path in root.rglob("*")
        if path.is_file() and not path.is_symlink()
    )


def provision_name_model(source_dir: Path, cache_dir: Path) -> Path:
    """Copy an installed spaCy model directory into ``cache_dir`` with a manifest."""
    source_dir = source_dir.expanduser().resolve()
    if not (source_dir / "meta.json").is_file() or not (source_dir / "config.cfg").is_file():
        raise NameModelError("name_model_source_invalid")
    cache_dir = cache_dir.expanduser().resolve()
    if cache_dir.exists():
        shutil.rmtree(cache_dir)
    shutil.copytree(source_dir, cache_dir)
    files: dict[str, dict[str, int | str]] = {}
    for relative in _relative_files(cache_dir):
        path = cache_dir / relative
        files[relative] = {"size": path.stat().st_size, "sha256": _sha256(path)}
    manifest = {
        "format_version": MANIFEST_VERSION,
        "model_name": NAME_MODEL_PACKAGE,
        "model_version": NAME_MODEL_VERSION,
        "files": files,
    }
    (cache_dir / MANIFEST_NAME).write_text(
        json.dumps(manifest, sort_keys=True, indent=2), encoding="utf-8"
    )
    return cache_dir


def verify_name_model_snapshot(model_dir: Path) -> None:
    """Validate pinned identity and every file hash before loading the model."""
    model_dir = model_dir.expanduser().resolve()
    if model_dir.is_symlink():
        raise NameModelError("name_model_snapshot_must_not_be_symlink")
    manifest_path = model_dir / MANIFEST_NAME
    if not manifest_path.is_file() or manifest_path.is_symlink():
        raise NameModelError("name_model_not_provisioned")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise NameModelError("name_model_manifest_invalid") from exc
    expected = {
        "format_version": MANIFEST_VERSION,
        "model_name": NAME_MODEL_PACKAGE,
        "model_version": NAME_MODEL_VERSION,
    }
    if not isinstance(manifest, dict) or any(manifest.get(k) != v for k, v in expected.items()):
        raise NameModelError("name_model_identity_mismatch")
    files = manifest.get("files")
    if not isinstance(files, dict) or not files:
        raise NameModelError("name_model_manifest_invalid")
    on_disk = set(_relative_files(model_dir)) - {MANIFEST_NAME}
    if on_disk != set(files):
        raise NameModelError("name_model_file_set_mismatch")
    for relative, record in files.items():
        path = model_dir / relative
        if (
            not path.is_file()
            or path.is_symlink()
            or not isinstance(record, dict)
            or path.stat().st_size != record.get("size")
            or _sha256(path) != record.get("sha256")
        ):
            raise NameModelError("name_model_file_integrity_failed")


def _installed_model_source() -> Path:
    """Locate the installed ``en_core_web_sm`` package data directory."""
    import en_core_web_sm  # type: ignore[import-not-found]

    base = Path(en_core_web_sm.__file__).parent
    candidate = base / f"{NAME_MODEL_PACKAGE}-{NAME_MODEL_VERSION}"
    if candidate.is_dir():
        return candidate
    # Fall back to the package directory itself if the layout differs.
    return base


def main() -> None:
    """CLI: ``python -m app.privacy_engine.name_model <cache-dir> [verify]``."""
    import argparse
    import sys

    parser = argparse.ArgumentParser(description="Provision/verify the AEGIS name model")
    parser.add_argument("cache_dir", help="target snapshot directory")
    parser.add_argument(
        "--verify",
        action="store_true",
        help="verify an existing snapshot instead of provisioning",
    )
    args = parser.parse_args()
    target = Path(args.cache_dir)
    if args.verify:
        try:
            verify_name_model_snapshot(target)
        except NameModelError as exc:
            print(f"name model verification failed: {exc}", file=sys.stderr)
            raise SystemExit(1) from exc
        print(f"name model snapshot verified: {target}")
        return
    provision_name_model(_installed_model_source(), target)
    print(f"provisioned name model at {target}")


if __name__ == "__main__":  # pragma: no cover - CLI entry point
    main()
