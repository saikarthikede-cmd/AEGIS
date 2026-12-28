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
from app.provider_gateway.credentials import default_credential_store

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
    if settings.allow_in_memory_credentials and not settings.mock_provider and (
        settings.environment != "development" or not settings.dev_mode
    ):
        raise RuntimeError(
            "In-memory provider credentials are only allowed in development mode"
        )
    # Re-assert logging configuration: uvicorn/alembic configure logging around
    # app import, and a silenced root logger would hide request auditing.
    configure_logging(settings.log_level, json_output=settings.log_json)
    # Recover a prior interrupted key rotation before opening the DPAPI keyring or
    # database. Rotation swaps sibling data directories and leaves a recovery
    # marker if power/process termination occurs between renames.
    from app.encrypted_storage.backup import recover_rotation

    recover_rotation(settings.data_dir)
    settings.ensure_directories()

    keyring = Keyring(
        settings.secrets_dir,
        allow_file_fallback=settings.dev_mode or settings.allow_file_key,
    )
    master_key = keyring.master_key()
    # A packaged build launches the backend as a child of the desktop shell, which
    # generates a fresh token per launch and passes it through the environment so
    # no plaintext token is ever written to disk. Development uses the DPAPI token.
    shell_token = os.environ.get("AEGIS_API_TOKEN", "").strip()
    if shell_token:
        if len(shell_token) < 32:
            raise RuntimeError("AEGIS_API_TOKEN is too short")
        api_token = shell_token
        logger.info("using shell-provided API token (packaged launch)")
    else:
        api_token = keyring.api_token()

    database = Database(settings.database_path)
    # From here on the engine owns pooled SQLite connections. If any later startup
    # step fails (a credential store, the dev token write, ...) we must dispose the
    # engine before re-raising, or the connection pool leaks and emits a
    # ResourceWarning that masks the real startup error. Startup is fail-closed:
    # the app refuses to serve on any failure.
    try:
        database.migrate()

        app.state.keyring = keyring
        app.state.db = database
        app.state.api_token = api_token
        app.state.blobs = BlobStoreFactory(settings.blobs_dir, master_key)
        if settings.allow_in_memory_credentials:
            from app.provider_gateway.credentials import InMemoryCredentialStore

            app.state.credentials = InMemoryCredentialStore()
        else:
            app.state.credentials = default_credential_store()
        app.state.desktop_approval_public_key = None
        app.state.started_at = time.monotonic()

        _write_dev_token(settings, api_token)
        # Load the application-scoped company word list before serving requests.
        # (In memory mode no file exists and load_company_terms registers an empty list.)
        from app.privacy_engine.company_terms_service import load_company_terms

        load_company_terms(app.state.blobs)

        # Configure offline name detection and warm the model in a background
        # thread so /health never waits for it. Fail-closed: if the model cannot
        # load, detection raises when used and preview is refused with a plain
        # message (D4 rule 7).
        from app.privacy_engine.detectors import configure_name_detection

        configure_name_detection(
            enabled=settings.name_detection_enabled,
            model_dir=settings.effective_name_model_cache,
        )
        if settings.name_detection_enabled:
            import threading

            from app.privacy_engine.names import warm_name_detector

            threading.Thread(
                target=warm_name_detector,
                args=(settings.effective_name_model_cache,),
                name="aegis-name-warmup",
                daemon=True,
            ).start()
    except BaseException:
        database.dispose()
        raise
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
