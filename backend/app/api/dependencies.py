"""Reusable API dependencies.

Security-critical values (settings, keyring, database) are read from
``request.app.state`` so tests can build isolated applications.
"""

from __future__ import annotations

import hmac
from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Header, Request
from sqlalchemy.orm import Session

from app.config import Settings
from app.core.database import Database
from app.core.exceptions import AuthenticationError
from app.encrypted_storage.blob_store import BlobStoreFactory
from app.encrypted_storage.keyring import Keyring


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_database(request: Request) -> Database:
    return request.app.state.db


def get_db(request: Request) -> Iterator[Session]:
    yield from request.app.state.db.session()


def get_keyring(request: Request) -> Keyring:
    return request.app.state.keyring


def get_blob_factory(request: Request) -> BlobStoreFactory:
    return request.app.state.blobs


def _extract_token(header_token: str | None, authorization: str | None) -> str | None:
    if header_token:
        return header_token.strip()
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return None


async def require_token(
    request: Request,
    x_aegis_token: Annotated[str | None, Header(alias="X-AEGIS-Token")] = None,
    authorization: Annotated[str | None, Header()] = None,
) -> None:
    """Authenticate the local desktop client.

    The token is generated on first run and stored DPAPI-protected. It is not a
    substitute for user authentication in a multi-user deployment; it prevents
    other local processes and web pages from casually driving the API.
    """
    provided = _extract_token(x_aegis_token, authorization)
    if not provided:
        raise AuthenticationError("Missing local API token")

    expected = request.app.state.api_token
    if not hmac.compare_digest(provided.encode("utf-8"), expected.encode("utf-8")):
        raise AuthenticationError("Invalid local API token")


SettingsDep = Annotated[Settings, Depends(get_settings)]
SessionDep = Annotated[Session, Depends(get_db)]
KeyringDep = Annotated[Keyring, Depends(get_keyring)]
BlobFactoryDep = Annotated[BlobStoreFactory, Depends(get_blob_factory)]
