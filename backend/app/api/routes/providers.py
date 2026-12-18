"""Credential and model management for providers.

API keys are write-only: they are stored in the Windows Credential Manager (or
an injected test store) and never echoed or logged. Recognising a pasted key is
done purely from its prefix — AEGIS never probes a provider with a key to find
out who it belongs to.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response, status
from pydantic import BaseModel, ConfigDict, Field, SecretStr

from app.api.dependencies import SessionDep, SettingsDep, require_token
from app.audit_engine.service import record_event
from app.core.app_settings import effective_egress_enabled
from app.core.exceptions import AegisError, NotFoundError
from app.provider_gateway.catalog import (
    PROVIDERS,
    credential_name,
    get_spec,
    recognise_key,
)
from app.provider_gateway.credentials import CredentialError
from app.provider_gateway.provider_settings import provider_model, set_provider_model

router = APIRouter(prefix="/providers", tags=["providers"], dependencies=[Depends(require_token)])

# Backwards-compatible name for the default provider's credential target.
GROQ_CREDENTIAL_NAME = credential_name("groq")


class ProviderInfoOut(BaseModel):
    name: str
    title: str
    configured: bool
    egress_enabled: bool
    endpoint: str
    model: str
    key_prefixes: list[str]
    data_warning: str


class ProviderListOut(BaseModel):
    items: list[ProviderInfoOut]
    total: int
    egress_enabled: bool


class SetCredentialIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    api_key: SecretStr = Field(min_length=8, max_length=512)


class SetModelIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    model: str = Field(min_length=1, max_length=120)


class RecogniseKeyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    api_key: SecretStr = Field(min_length=1, max_length=512)


class RecogniseKeyOut(BaseModel):
    provider: str | None
    unsupported: str | None


def _unavailable() -> AegisError:
    error = AegisError("Secure provider credential storage is unavailable")
    error.code = "credential_store_unavailable"
    error.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return error


def _not_found() -> NotFoundError:
    return NotFoundError("Provider not found")


def _status(spec, request: Request, session) -> ProviderInfoOut:  # type: ignore[no-untyped-def]
    try:
        configured = bool(request.app.state.credentials.get(credential_name(spec.name)))
    except CredentialError as exc:
        raise _unavailable() from exc
    settings = request.app.state.settings
    return ProviderInfoOut(
        name=spec.name,
        title=spec.title,
        configured=configured,
        egress_enabled=effective_egress_enabled(settings, session),
        endpoint=spec.base_url,
        model=provider_model(session, spec.name),
        key_prefixes=list(spec.key_prefixes),
        data_warning=spec.data_warning,
    )


@router.get("", response_model=ProviderListOut)
def list_providers(
    request: Request, settings: SettingsDep, session: SessionDep
) -> ProviderListOut:
    items = [_status(spec, request, session) for spec in PROVIDERS.values()]
    return ProviderListOut(
        items=items,
        total=len(items),
        egress_enabled=effective_egress_enabled(settings, session),
    )


@router.post("/recognise", response_model=RecogniseKeyOut)
def recognise(payload: RecogniseKeyIn) -> RecogniseKeyOut:
    """Suggest which provider a pasted key belongs to, by prefix only."""
    provider, unsupported = recognise_key(payload.api_key.get_secret_value())
    return RecogniseKeyOut(provider=provider, unsupported=unsupported)


@router.get("/{name}", response_model=ProviderInfoOut)
def provider_status(
    name: str, request: Request, settings: SettingsDep, session: SessionDep
) -> ProviderInfoOut:
    spec = get_spec(name)
    if spec is None:
        raise _not_found()
    return _status(spec, request, session)


@router.put("/{name}/credential", status_code=status.HTTP_204_NO_CONTENT)
def set_credential(
    name: str,
    payload: SetCredentialIn,
    request: Request,
    session: SessionDep,
) -> Response:
    spec = get_spec(name)
    if spec is None:
        raise _not_found()
    try:
        request.app.state.credentials.set(
            credential_name(name), payload.api_key.get_secret_value()
        )
    except CredentialError as exc:
        raise _unavailable() from exc
    # Metadata-only audit: provider and action, never the key.
    record_event(session, "provider.credential_stored", payload={"provider": name})
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/{name}/credential", status_code=status.HTTP_204_NO_CONTENT)
def delete_credential(name: str, request: Request, session: SessionDep) -> Response:
    spec = get_spec(name)
    if spec is None:
        raise _not_found()
    try:
        request.app.state.credentials.delete(credential_name(name))
    except CredentialError as exc:
        raise _unavailable() from exc
    record_event(session, "provider.credential_removed", payload={"provider": name})
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put("/{name}/model", response_model=ProviderInfoOut)
def set_model(
    name: str,
    payload: SetModelIn,
    request: Request,
    settings: SettingsDep,
    session: SessionDep,
) -> ProviderInfoOut:
    spec = get_spec(name)
    if spec is None:
        raise _not_found()
    try:
        set_provider_model(session, name, payload.model)
    except ValueError as exc:
        error = AegisError("Invalid model name")
        error.code = str(exc)
        error.status_code = status.HTTP_422_UNPROCESSABLE_ENTITY
        raise error from exc
    record_event(
        session, "provider.model_changed", payload={"provider": name, "model": payload.model}
    )
    session.commit()
    return _status(spec, request, session)
