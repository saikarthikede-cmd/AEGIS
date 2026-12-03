"""Application lifecycle: startup state construction and shutdown.

Startup is fail-closed. If the keyring, database or migrations cannot be
initialised, the process refuses to serve requests rather than running with
degraded security controls.
"""

from __future__ import annotations

import logging
import os
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.config import Settings
from app.core.database import Database
from app.core.logging import configure_logging
from app.encrypted_storage.blob_store import BlobStoreFactory
from app.encrypted_storage.keyring import Keyring

logger = logging.getLogger(__name__)


def _write_dev_token(settings: Settings, token: str) -> None:
    """Write a plaintext token for the Vite dev server only.

    This path is never created when ``dev_mode`` is false. The file lives inside
    ``%LOCALAPPDATA%`` which is ACL-restricted to the current user, but plaintext
    remains a residual risk documented in SECURITY_DESIGN.md.
    """
    if not settings.dev_mode:
        return
    path = settings.dev_token_path
    tmp = path.with_suffix(".tmp")
    tmp.write_text(token, encoding="ascii")
    os.replace(tmp, path)
    logger.warning("DEV MODE: plaintext dev token written to %s", path)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings: Settings = app.state.settings
    # Re-assert logging configuration: uvicorn/alembic configure logging around
    # app import, and a silenced root logger would hide request auditing.
    configure_logging(settings.log_level)
    settings.ensure_directories()

    keyring = Keyring(settings.secrets_dir, allow_file_fallback=settings.dev_mode)
    master_key = keyring.master_key()
    api_token = keyring.api_token()

    database = Database(settings.database_path)
    database.migrate()

    app.state.keyring = keyring
    app.state.db = database
    app.state.api_token = api_token
    app.state.blobs = BlobStoreFactory(settings.blobs_dir, master_key)
    app.state.started_at = time.monotonic()

    _write_dev_token(settings, api_token)
    logger.info(
        "aegis backend ready mode=%s env=%s data_dir=%s",
        settings.operating_mode,
        settings.environment,
        settings.data_dir,
    )
    try:
        yield
    finally:
        database.dispose()
        app.state.api_token = ""
        logger.info("aegis backend stopped")
