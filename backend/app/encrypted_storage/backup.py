"""Encrypted AEGIS backup/restore and crash-safe master-key rotation.

Portable backup container v1:
    magic(8) || salt(16) || nonce(12) || AES-256-GCM(zip archive) || tag(16)

PBKDF2-HMAC-SHA256 (600k iterations) derives the archive key from an operator
passphrase. The complete ZIP (including names/manifest) is encrypted, not merely its
files. It contains a SQLite online snapshot (metadata only), encrypted workspace blob
files, and the master key wrapped under the backup key. On restore the master key is
rewrapped with the current Windows user's DPAPI. Provider credentials and embedding
weights are excluded. Restore refuses to overwrite a non-empty destination.

CLI:
    python -m app.encrypted_storage.backup export <file.aegisbak>
    python -m app.encrypted_storage.backup restore <file.aegisbak> --data-dir <empty dir>
    python -m app.encrypted_storage.backup rotate --backup <pre-rotation.aegisbak>

Stop AEGIS before these operations. Keep the passphrase separate from the backup file;
loss of either prevents recovery. Backups are metadata/content confidentiality artifacts:
protect their destination and passphrase as you would the original data.
"""

from __future__ import annotations

import argparse
import getpass
import hashlib
import json
import os
import shutil
import socket
import sqlite3
import sys
import tempfile
import uuid
import zipfile
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import BinaryIO

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

from app.config import Settings
from app.encrypted_storage.crypto import KEY_LEN

BACKUP_MAGIC = b"AEGISBK1"
SALT_LEN = 16
NONCE_LEN = 12
TAG_LEN = 16
KDF_ITERATIONS = 600_000
MIN_PASSPHRASE_CHARS = 12
CHUNK_SIZE = 1024 * 1024
MAX_ARCHIVE_ENTRIES = 1_000_000
MAX_ARCHIVE_BYTES = 50 * 1024 * 1024 * 1024
MAX_METADATA_DB_BYTES = 512 * 1024 * 1024
DATABASE_PATH = "aegis.db"
MASTER_KEY_RECORD = "secrets/master-key.wrap"
MASTER_KEY_FILE = "secrets/master.key.dpapi"
ROTATION_MARKER = ".aegis-rotation-ready"
MANIFEST_PATH = "backup-manifest.json"
_MASTER_AAD = b"aegis-backup:master-key:v1"


class BackupError(Exception):
    """Safe operator-facing error; contains no key material."""


def _require_windows() -> None:
    if sys.platform != "win32":
        raise BackupError("Backup, restore, and key rotation require Windows DPAPI")


def _require_backend_stopped(port: int) -> None:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.2):
            raise BackupError("Stop AEGIS before backup, restore, or key rotation")
    except BackupError:
        raise
    except OSError:
        return


def _derive_key(passphrase: str, salt: bytes) -> bytes:
    if len(passphrase) < MIN_PASSPHRASE_CHARS:
        raise BackupError(f"Passphrase must be at least {MIN_PASSPHRASE_CHARS} characters")
    return PBKDF2HMAC(
        algorithm=hashes.SHA256(), length=KEY_LEN, salt=salt, iterations=KDF_ITERATIONS
    ).derive(passphrase.encode("utf-8"))


def _hash_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(CHUNK_SIZE), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _sqlite_snapshot(source_path: Path, destination: Path) -> None:
    source = sqlite3.connect(f"file:{source_path.as_posix()}?mode=ro", uri=True)
    target = sqlite3.connect(destination)
    try:
        source.backup(target)
        check = target.execute("PRAGMA quick_check").fetchone()
        if not check or check[0] != "ok":
            raise BackupError("SQLite snapshot failed its integrity check")
    finally:
        target.close()
        source.close()


def _wrap_master_key(master_key: bytes, backup_key: bytes) -> bytes:
    nonce = os.urandom(NONCE_LEN)
    return nonce + AESGCM(backup_key).encrypt(nonce, master_key, _MASTER_AAD)


def _unwrap_master_key(wrapped: bytes, backup_key: bytes) -> bytes:
    if len(wrapped) != NONCE_LEN + KEY_LEN + TAG_LEN:
        raise BackupError("Backup master-key record is malformed")
    try:
        return AESGCM(backup_key).decrypt(wrapped[:NONCE_LEN], wrapped[NONCE_LEN:], _MASTER_AAD)
    except InvalidTag as exc:
        raise BackupError("Incorrect passphrase or backup integrity check failed") from exc


def _safe_member(name: str) -> bool:
    path = PurePosixPath(name)
    return (
        bool(path.parts) and not path.is_absolute() and ".." not in path.parts and "\\" not in name
    )


class _GcmZipWriter:
    """Non-seekable write-only sink encrypting ZIP output as it is produced."""

    def __init__(self, destination: BinaryIO, key: bytes, nonce: bytes):
        self._destination = destination
        self._encryptor = Cipher(algorithms.AES(key), modes.GCM(nonce)).encryptor()
        self._position = 0

    def write(self, data: bytes) -> int:
        self._destination.write(self._encryptor.update(data))
        self._position += len(data)
        return len(data)

    def tell(self) -> int:
        return self._position

    def seekable(self) -> bool:
        return False

    def flush(self) -> None:
        self._destination.flush()

    def finish(self) -> None:
        self._destination.write(self._encryptor.finalize())
        self._destination.write(self._encryptor.tag)
        self._destination.flush()
        os.fsync(self._destination.fileno())


def _encrypted_zip_reader(backup_path: Path, staging_zip: Path, passphrase: str) -> bytes:
    """Authenticate the full encrypted archive before returning its derived key."""
    with backup_path.open("rb") as source:
        header_len = len(BACKUP_MAGIC) + SALT_LEN + NONCE_LEN
        header = source.read(header_len)
        if len(header) != header_len or not header.startswith(BACKUP_MAGIC):
            raise BackupError("Unsupported or truncated backup format")
        salt = header[len(BACKUP_MAGIC) : len(BACKUP_MAGIC) + SALT_LEN]
        nonce = header[-NONCE_LEN:]
        source.seek(0, os.SEEK_END)
        total = source.tell()
        if total < header_len + TAG_LEN:
            raise BackupError("Backup is truncated")
        cipher_len = total - header_len - TAG_LEN
        source.seek(total - TAG_LEN)
        tag = source.read(TAG_LEN)
        source.seek(header_len)
        key = _derive_key(passphrase, salt)
        decryptor = Cipher(algorithms.AES(key), modes.GCM(nonce, tag)).decryptor()
        remaining = cipher_len
        try:
            with staging_zip.open("wb") as target:
                while remaining:
                    chunk = source.read(min(CHUNK_SIZE, remaining))
                    if not chunk:
                        raise BackupError("Backup is truncated")
                    remaining -= len(chunk)
                    target.write(decryptor.update(chunk))
                target.write(decryptor.finalize())
        except InvalidTag as exc:
            staging_zip.unlink(missing_ok=True)
            raise BackupError("Incorrect passphrase or backup integrity check failed") from exc
        return key


def export_backup(
    data_dir: Path, destination: Path, passphrase: str, *, port: int = 8765
) -> dict[str, object]:
    """Create a portable encrypted snapshot without ever writing a plaintext ZIP."""
    _require_windows()
    _require_backend_stopped(port)
    data_dir = data_dir.expanduser().resolve()
    destination = destination.expanduser().resolve()
    if destination == data_dir or data_dir in destination.parents:
        raise BackupError("Backup destination must be outside the AEGIS data directory")
    db_path = data_dir / DATABASE_PATH
    master_path = data_dir / MASTER_KEY_FILE
    if not db_path.is_file() or not master_path.is_file():
        raise BackupError("AEGIS database or DPAPI master key is missing")
    if db_path.stat().st_size > MAX_METADATA_DB_BYTES:
        raise BackupError("Metadata database exceeds the backup size limit")

    from app.encrypted_storage import dpapi

    try:
        master_key = dpapi.unprotect(master_path.read_bytes())
    except Exception as exc:  # noqa: BLE001
        raise BackupError("Could not unwrap the AEGIS master key for backup") from exc
    if len(master_key) != KEY_LEN:
        raise BackupError("AEGIS master key has an invalid length")

    # SQLite online backup is kept in memory: no plaintext DB snapshot is left on disk.
    src = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True)
    db_mem = sqlite3.connect(":memory:")
    try:
        src.backup(db_mem)
        check = db_mem.execute("PRAGMA quick_check").fetchone()
        if not check or check[0] != "ok":
            raise BackupError("SQLite snapshot failed its integrity check")
        db_bytes = db_mem.serialize()
    finally:
        db_mem.close()
        src.close()

    salt = os.urandom(SALT_LEN)
    key = _derive_key(passphrase, salt)
    manifest_entries: list[dict[str, object]] = []
    destination.parent.mkdir(parents=True, exist_ok=True)
    temp_output = destination.with_name(f".{destination.name}.{uuid.uuid4().hex}.tmp")
    blob_files = (
        sorted((data_dir / "blobs").rglob("*.bin")) if (data_dir / "blobs").exists() else []
    )
    if len(blob_files) + 3 > MAX_ARCHIVE_ENTRIES:
        raise BackupError("Backup contains too many files")
    blob_total = sum(path.stat().st_size for path in blob_files)
    if blob_total + len(db_bytes) > MAX_ARCHIVE_BYTES:
        raise BackupError("Backup exceeds the supported size limit")
    try:
        with temp_output.open("wb") as output:
            nonce = os.urandom(NONCE_LEN)
            output.write(BACKUP_MAGIC + salt + nonce)
            writer = _GcmZipWriter(output, key, nonce)
            # ZipFile sees a non-seekable sink and writes data descriptors.
            with zipfile.ZipFile(writer, mode="w", compression=zipfile.ZIP_STORED) as archive:

                def add_bytes(path: str, payload: bytes) -> None:
                    if not _safe_member(path):
                        raise BackupError("Refusing to include an unsafe path")
                    digest = hashlib.sha256(payload).hexdigest()
                    archive.writestr(path, payload)
                    manifest_entries.append({"path": path, "size": len(payload), "sha256": digest})

                add_bytes(DATABASE_PATH, db_bytes)
                add_bytes(MASTER_KEY_RECORD, _wrap_master_key(master_key, key))
                for blob_path in blob_files:
                    if blob_path.is_symlink() or not blob_path.is_file():
                        raise BackupError("Refusing to include a non-regular blob path")
                    rel = blob_path.relative_to(data_dir).as_posix()
                    if not _safe_member(rel):
                        raise BackupError("Refusing to include an unsafe blob path")
                    digest = _hash_file(blob_path)
                    with archive.open(rel, "w") as target, blob_path.open("rb") as source:
                        shutil.copyfileobj(source, target, length=CHUNK_SIZE)
                    manifest_entries.append(
                        {"path": rel, "size": blob_path.stat().st_size, "sha256": digest}
                    )
                manifest = {
                    "format_version": 1,
                    "created_at": datetime.now(UTC).isoformat(),
                    "entries": manifest_entries,
                    "excludes": [
                        "Windows Credential Manager credentials",
                        "embedding model weights",
                    ],
                }
                archive.writestr(
                    MANIFEST_PATH, json.dumps(manifest, sort_keys=True, separators=(",", ":"))
                )
            writer.finish()
        os.replace(temp_output, destination)
        return {"path": str(destination), "blob_count": len(blob_files), "format_version": 1}
    finally:
        temp_output.unlink(missing_ok=True)


def restore_backup(
    backup_path: Path, data_dir: Path, passphrase: str, *, port: int = 8765
) -> dict[str, object]:
    """Authenticate/decrypt to a private staging ZIP, validate, then atomically restore."""
    _require_windows()
    _require_backend_stopped(port)
    backup_path = backup_path.expanduser().resolve()
    data_dir = data_dir.expanduser().resolve()
    if not backup_path.is_file():
        raise BackupError("Backup file does not exist")
    if data_dir.exists() and any(data_dir.iterdir()):
        raise BackupError(
            "Restore destination must be empty; refusing to overwrite existing AEGIS data"
        )
    data_dir.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".aegis-restore-", dir=data_dir.parent))
    zip_path = staging / "archive.zip"
    extracted = staging / "data"
    extracted.mkdir()
    try:
        key = _encrypted_zip_reader(backup_path, zip_path, passphrase)
        with zipfile.ZipFile(zip_path, "r") as archive:
            infos = archive.infolist()
            if not infos or len(infos) > MAX_ARCHIVE_ENTRIES:
                raise BackupError("Backup has an invalid number of entries")
            if len({info.filename for info in infos}) != len(infos):
                raise BackupError("Backup contains duplicate archive paths")
            total = 0
            for info in infos:
                if not _safe_member(info.filename) or info.is_dir():
                    raise BackupError("Backup contains an unsafe path")
                if info.external_attr >> 16 & 0o170000 == 0o120000:
                    raise BackupError("Backup contains a symbolic link")
                total += info.file_size
                if total > MAX_ARCHIVE_BYTES:
                    raise BackupError("Backup exceeds the restore size limit")
            if MANIFEST_PATH not in archive.namelist():
                raise BackupError("Backup manifest is missing")
            manifest = json.loads(archive.read(MANIFEST_PATH))
            if not isinstance(manifest, dict) or manifest.get("format_version") != 1:
                raise BackupError("Unsupported backup manifest")
            entries = manifest.get("entries")
            if not isinstance(entries, list) or len(entries) + 1 != len(infos):
                raise BackupError("Backup manifest does not cover all data entries")
            seen: set[str] = set()
            for record in entries:
                if not isinstance(record, dict):
                    raise BackupError("Backup manifest entry is malformed")
                name = record.get("path")
                if not _safe_member(name) or name == MANIFEST_PATH or name in seen:
                    raise BackupError("Backup manifest contains an unsafe/duplicate path")
                seen.add(name)
                info = archive.getinfo(name)
                if info.file_size != record.get("size"):
                    raise BackupError("Backup entry size does not match manifest")
                target = (extracted / Path(*PurePosixPath(name).parts)).resolve()
                if extracted.resolve() not in target.parents:
                    raise BackupError("Backup path escapes staging")
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(info) as source, target.open("wb") as output:
                    shutil.copyfileobj(source, output, length=CHUNK_SIZE)
                if _hash_file(target) != record.get("sha256"):
                    raise BackupError("Backup entry hash does not match manifest")
            if seen != set(archive.namelist()) - {MANIFEST_PATH}:
                raise BackupError("Backup contains unlisted files")

        db_path = extracted / DATABASE_PATH
        wrapped_path = extracted / MASTER_KEY_RECORD
        if not db_path.is_file() or not wrapped_path.is_file():
            raise BackupError("Backup is missing database/master key")
        connection = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True)
        try:
            check = connection.execute("PRAGMA quick_check").fetchone()
            tables = {
                row[0]
                for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
            }
        finally:
            connection.close()
        if not check or check[0] != "ok" or not {"alembic_version", "workspaces"}.issubset(tables):
            raise BackupError("Backup database failed integrity/schema validation")
        from app.encrypted_storage import dpapi

        master_key = _unwrap_master_key(wrapped_path.read_bytes(), key)
        if len(master_key) != KEY_LEN:
            raise BackupError("Backup master key has invalid length")
        (extracted / MASTER_KEY_FILE).parent.mkdir(parents=True, exist_ok=True)
        (extracted / MASTER_KEY_FILE).write_bytes(
            dpapi.protect(master_key, description="AEGIS master key")
        )
        wrapped_path.unlink()
        workspaces = _count_workspaces(db_path)
        blobs = (
            sum(1 for _ in (extracted / "blobs").rglob("*.bin"))
            if (extracted / "blobs").exists()
            else 0
        )
        # Windows cannot os.replace() onto an existing directory. The destination
        # is guaranteed empty by the check above, so remove it first, then the
        # rename is atomic on the same volume.
        if data_dir.exists():
            data_dir.rmdir()
        os.replace(extracted, data_dir)
        return {"path": str(backup_path), "workspace_count": workspaces, "blob_count": blobs}
    except BackupError:
        raise
    except (zipfile.BadZipFile, json.JSONDecodeError, OSError, sqlite3.DatabaseError) as exc:
        raise BackupError("Backup is corrupt or could not be restored") from exc
    finally:
        shutil.rmtree(staging, ignore_errors=True)


def _known_blob_ids(session, workspace_id: str) -> list[str]:
    """Derive all blob IDs referenced by database rows plus fixed workspace IDs."""
    from sqlalchemy import select

    from app.document_engine.models import Document
    from app.document_engine.service import chunks_blob_id, extracted_blob_id, original_blob_id
    from app.local_intelligence.service import INDEX_BLOB_ID
    from app.orchestrator.task_models import TaskRun
    from app.privacy_engine.contracts import report_blob_id, sanitized_blob_id, tokenmap_blob_id
    from app.provider_gateway.approval_models import Approval, approval_payload_blob_id
    from app.provider_gateway.result_broker import result_blob_id

    ids: list[str] = [tokenmap_blob_id(), INDEX_BLOB_ID]
    for doc_id in session.execute(
        select(Document.id).where(Document.workspace_id == workspace_id)
    ).scalars():
        ids.extend(
            [
                original_blob_id(doc_id),
                extracted_blob_id(doc_id),
                chunks_blob_id(doc_id),
                report_blob_id(doc_id),
                sanitized_blob_id(doc_id),
            ]
        )
    for approval_id in session.execute(
        select(Approval.id).where(Approval.workspace_id == workspace_id)
    ).scalars():
        ids.append(approval_payload_blob_id(approval_id))
    for result_id in session.execute(
        select(TaskRun.result_id).where(
            TaskRun.workspace_id == workspace_id, TaskRun.result_id.is_not(None)
        )
    ).scalars():
        ids.append(result_blob_id(result_id))
    return ids


def recover_rotation(data_dir: Path) -> None:
    """Recover or clean sibling directories left by an interrupted rotation."""
    data_dir = data_dir.expanduser().resolve()
    staging = data_dir.with_name(data_dir.name + ".rotating")
    previous = data_dir.with_name(data_dir.name + ".rotation-previous")

    def complete(path: Path) -> bool:
        return (path / DATABASE_PATH).is_file() and (path / MASTER_KEY_FILE).is_file()

    if previous.exists():
        if not complete(data_dir):
            if data_dir.exists():
                shutil.rmtree(data_dir, ignore_errors=True)
            os.replace(previous, data_dir)
        else:
            shutil.rmtree(previous, ignore_errors=True)
    if staging.exists():
        shutil.rmtree(staging, ignore_errors=True)
    if not data_dir.exists() and previous.exists():
        raise BackupError("Interrupted key rotation could not be recovered")


def collect_rotation_plan(session) -> dict[str, list[str]]:
    """Return the workspace -> known-blob-id map needed for rotation.

    Rotation must not hold SQLite open while swapping the data directory (Windows
    locks open files), so metadata is gathered first and the DB is closed before
    :func:`rotate_master_key` runs.
    """
    from sqlalchemy import select

    from app.workspace.models import Workspace

    return {
        workspace_id: _known_blob_ids(session, workspace_id)
        for workspace_id in session.execute(select(Workspace.id)).scalars()
    }


def rotate_master_key(
    data_dir: Path, plan: dict[str, list[str]], *, port: int = 8765
) -> dict[str, object]:
    """Rotate the master key by staging a full new data tree, then swapping.

    The caller must have closed the database and stopped AEGIS; the CLI takes a
    pre-rotation backup and enforces both.
    """
    _require_windows()
    _require_backend_stopped(port)
    from app.encrypted_storage import dpapi
    from app.encrypted_storage.blob_store import BlobStoreFactory

    data_dir = data_dir.expanduser().resolve()
    staging = data_dir.with_name(data_dir.name + ".rotating")
    previous = data_dir.with_name(data_dir.name + ".rotation-previous")
    recover_rotation(data_dir)
    master_path = data_dir / MASTER_KEY_FILE
    if not master_path.is_file():
        raise BackupError("AEGIS master key is missing")
    try:
        old_master = dpapi.unprotect(master_path.read_bytes())
    except Exception as exc:  # noqa: BLE001
        raise BackupError("Could not unwrap the AEGIS master key for rotation") from exc
    if len(old_master) != KEY_LEN:
        raise BackupError("AEGIS master key has invalid length")
    new_master = os.urandom(KEY_LEN)
    rotated = 0
    try:
        # Copy the live tree, but exclude SQLite WAL/SHM sidecars which may be
        # locked and are unnecessary once a fresh consistent snapshot is taken. The
        # copied aegis.db is then replaced by that snapshot so the staged tree is
        # self-consistent.
        shutil.copytree(
            data_dir,
            staging,
            ignore=shutil.ignore_patterns("*.db-wal", "*.db-shm", "*.db-journal"),
        )
        _sqlite_snapshot(data_dir / DATABASE_PATH, staging / DATABASE_PATH)
        old_factory = BlobStoreFactory(data_dir / "blobs", old_master)
        new_factory = BlobStoreFactory(staging / "blobs", new_master)
        for workspace_id, blob_ids in plan.items():
            old_store = old_factory.for_workspace(workspace_id)
            new_store = new_factory.for_workspace(workspace_id)
            expected: set[str] = set()
            for blob_id in blob_ids:
                expected.add(old_store.relative_blob_path(str(old_store.path_for(blob_id))))
                if old_store.has(blob_id):
                    new_store.copy_blob_from(old_store, blob_id)
                    rotated += 1
            on_disk = {
                old_store.relative_blob_path(str(path)) for path in old_store.iter_blob_paths()
            }
            if on_disk - expected:
                raise BackupError(
                    f"Workspace {workspace_id} has unreferenced blobs; refusing rotation"
                )
        # Re-encrypt application-level (non-workspace) blobs under the new key too.
        from app.encrypted_storage.app_blobs import APP_BLOBS

        for purpose, _blob_id in APP_BLOBS:
            old_app = old_factory.for_purpose(purpose)
            new_app = new_factory.for_purpose(purpose)
            expected_app: set[str] = set()
            for _, app_blob_id in (b for b in APP_BLOBS if b[0] == purpose):
                expected_app.add(
                    old_app.relative_blob_path(str(old_app.path_for(app_blob_id)))
                )
                if old_app.has(app_blob_id):
                    new_app.copy_blob_from(old_app, app_blob_id)
                    rotated += 1
            on_disk_app = {
                old_app.relative_blob_path(str(path)) for path in old_app.iter_blob_paths()
            }
            if on_disk_app - expected_app:
                raise BackupError(
                    f"Unreferenced application blobs for purpose {purpose}; refusing rotation"
                )
        (staging / MASTER_KEY_FILE).write_bytes(
            dpapi.protect(new_master, description="AEGIS master key")
        )
        os.replace(data_dir, previous)
        try:
            os.replace(staging, data_dir)
        except OSError:
            if not data_dir.exists() and previous.exists():
                os.replace(previous, data_dir)
            raise
        shutil.rmtree(previous, ignore_errors=True)
        return {"rotated_blobs": rotated, "workspaces": len(plan)}
    finally:
        if staging.exists():
            shutil.rmtree(staging, ignore_errors=True)


def _count_workspaces(db_path: Path) -> int:
    connection = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True)
    try:
        return int(
            connection.execute(
                "SELECT COUNT(*) FROM workspaces WHERE deleted_at IS NULL"
            ).fetchone()[0]
        )
    finally:
        connection.close()


def _prompt_passphrase(confirm: bool = False) -> str:
    password = getpass.getpass("Backup passphrase (minimum 12 characters): ")
    if len(password) < MIN_PASSPHRASE_CHARS:
        raise BackupError(f"Passphrase must be at least {MIN_PASSPHRASE_CHARS} characters")
    if confirm and getpass.getpass("Repeat passphrase: ") != password:
        raise BackupError("Passphrases did not match")
    return password


def main() -> int:
    parser = argparse.ArgumentParser(description="Encrypted AEGIS backup, restore and key rotation")
    sub = parser.add_subparsers(dest="command", required=True)
    export = sub.add_parser("export", help="create an encrypted backup")
    export.add_argument("path", type=Path)
    restore = sub.add_parser("restore", help="restore into an empty data directory")
    restore.add_argument("path", type=Path)
    restore.add_argument("--data-dir", type=Path, required=True)
    rotate = sub.add_parser("rotate", help="rotate the master key; backend must be stopped")
    rotate.add_argument(
        "--backup", type=Path, required=True, help="fresh encrypted pre-rotation backup destination"
    )
    args = parser.parse_args()
    settings = Settings()
    try:
        if args.command == "export":
            result = export_backup(
                settings.data_dir, args.path, _prompt_passphrase(confirm=True), port=settings.port
            )
            print(f"Encrypted backup created: {result['path']} (blobs={result['blob_count']})")
        elif args.command == "restore":
            result = restore_backup(
                args.path, args.data_dir, _prompt_passphrase(), port=settings.port
            )
            print(
                f"Backup restored: workspaces={result['workspace_count']} "
                f"blobs={result['blob_count']}"
            )
        else:
            # Require a fresh backup before rotation; use the same confirmed passphrase.
            password = _prompt_passphrase(confirm=True)
            backup = export_backup(settings.data_dir, args.backup, password, port=settings.port)
            from app.core.database import Database

            # Collect the plan, then close SQLite before touching the data tree,
            # because Windows locks open files during the directory swap.
            db = Database(settings.database_path)
            session = db.session_factory()
            try:
                plan = collect_rotation_plan(session)
            finally:
                session.close()
                db.dispose()
            result = rotate_master_key(settings.data_dir, plan, port=settings.port)
            print(f"Pre-rotation backup: {backup['path']}")
            print(
                f"Master key rotated: blobs={result['rotated_blobs']} "
                f"workspaces={result['workspaces']}"
            )
        return 0
    except BackupError as exc:
        print(f"Operation failed: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
