"""Hash-pinned explicit provisioning for the local FastEmbed model.

This is the only AEGIS path that downloads weights. Normal startup and
inference require a local snapshot and never fetch model files.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
from pathlib import Path

from huggingface_hub import snapshot_download

MODEL_NAME = "BAAI/bge-small-en-v1.5"
MODEL_REPOSITORY = "Qdrant/bge-small-en-v1.5-onnx-Q"
MODEL_REVISION = "aa8f8b060edb00e03bfdd08813a2949946c8ba55"
MODEL_FILES = (
    "config.json",
    "model_optimized.onnx",
    "ort_config.json",
    "special_tokens_map.json",
    "tokenizer.json",
    "tokenizer_config.json",
    "vocab.txt",
)
MANIFEST_NAME = "aegis-model-manifest.json"
MANIFEST_VERSION = 1


def provision_model(cache_dir: Path) -> Path:
    """Download the pinned public model into staging and atomically activate it."""
    cache_dir = cache_dir.expanduser().resolve()
    if cache_dir.is_symlink():
        raise ValueError("embedding_cache_must_not_be_symlink")
    cache_dir.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".aegis-model-", dir=cache_dir.parent))
    try:
        resolved = Path(
            snapshot_download(
                repo_id=MODEL_REPOSITORY,
                revision=MODEL_REVISION,
                allow_patterns=list(MODEL_FILES),
                local_dir=staging,
            )
        ).resolve()
        if resolved != staging.resolve():
            # local_dir should make this equal; refuse unexpected cache redirection.
            raise RuntimeError("model_download_path_unexpected")
        files: dict[str, dict[str, int | str]] = {}
        for relative in MODEL_FILES:
            path = staging / relative
            if not path.is_file() or path.is_symlink():
                raise RuntimeError(f"Required model file missing or unsafe: {relative}")
            files[relative] = {
                "size": path.stat().st_size,
                "sha256": _sha256(path),
            }
        manifest = {
            "format_version": MANIFEST_VERSION,
            "model_name": MODEL_NAME,
            "repository": MODEL_REPOSITORY,
            "revision": MODEL_REVISION,
            "files": files,
        }
        (staging / MANIFEST_NAME).write_text(
            json.dumps(manifest, sort_keys=True, indent=2), encoding="utf-8"
        )
        backup = cache_dir.with_name(f".{cache_dir.name}.previous")
        if backup.exists():
            shutil.rmtree(backup)
        if cache_dir.exists():
            os.replace(cache_dir, backup)
        try:
            os.replace(staging, cache_dir)
        except OSError:
            if backup.exists() and not cache_dir.exists():
                os.replace(backup, cache_dir)
            raise
        if backup.exists():
            shutil.rmtree(backup)
        return cache_dir
    finally:
        if staging.exists():
            shutil.rmtree(staging, ignore_errors=True)


def verify_model_snapshot(model_dir: Path) -> None:
    """Validate pinned identity and hashes before loading local model files."""
    model_dir = model_dir.expanduser().resolve()
    if model_dir.is_symlink():
        raise ValueError("embedding_model_snapshot_must_not_be_symlink")
    manifest_path = model_dir / MANIFEST_NAME
    if not manifest_path.is_file() or manifest_path.is_symlink():
        raise ValueError("embedding_model_not_provisioned")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("embedding_model_manifest_invalid") from exc
    expected = {
        "format_version": MANIFEST_VERSION,
        "model_name": MODEL_NAME,
        "repository": MODEL_REPOSITORY,
        "revision": MODEL_REVISION,
    }
    if not isinstance(manifest, dict) or any(manifest.get(k) != v for k, v in expected.items()):
        raise ValueError("embedding_model_identity_mismatch")
    files = manifest.get("files")
    if not isinstance(files, dict) or set(files) != set(MODEL_FILES):
        raise ValueError("embedding_model_manifest_invalid")
    for relative in MODEL_FILES:
        path = model_dir / relative
        record = files.get(relative)
        if (
            not path.is_file()
            or path.is_symlink()
            or not isinstance(record, dict)
            or path.stat().st_size != record.get("size")
            or _sha256(path) != record.get("sha256")
        ):
            raise ValueError("embedding_model_file_integrity_failed")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> None:
    """Explicit CLI: ``aegis-provision-embedding-model --download``."""
    import argparse

    from app.config import get_settings

    parser = argparse.ArgumentParser(description="Provision AEGIS's local embedding model")
    parser.add_argument(
        "--download",
        action="store_true",
        help="download the pinned public model revision (network access required)",
    )
    args = parser.parse_args()
    settings = get_settings()
    # Always download into the data directory. Never write into the install
    # folder, which may be read-only or shared between users. Loading can still
    # prefer an explicit cache, but provisioning itself has one safe target.
    target = settings.data_dir / "models" / "fastembed"
    if not args.download:
        print(
            "No download performed. Re-run with --download to fetch the pinned model.\n"
            f"Model: {MODEL_NAME}\nRevision: {MODEL_REVISION}\n"
            f"Cache: {target}"
        )
        return
    path = provision_model(target)
    print(f"Provisioned {MODEL_NAME} ({MODEL_REVISION}) at {path}")
