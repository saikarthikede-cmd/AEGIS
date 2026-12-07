"""Credential-management API: values are write-only and never echoed/logged."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response, status
from pydantic import BaseModel, ConfigDict, Field, SecretStr

from app.api.dependencies import require_token
from app.core.exceptions import AegisError
from app.provider_gateway.credentials import CredentialError

router = APIRouter(prefix="/providers", tags=["providers"], dependencies=[Depends(require_token)])
GROQ_CREDENTIAL_NAME = "aegis:provider:groq:api-key"


class ProviderInfoOut(BaseModel):
    name: str
    configured: bool
    egress_enabled: bool
    endpoint: str
    model: str


class SetCredentialIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    api_key: SecretStr = Field(min_length=20, max_length=512)


def _unavailable() -> AegisError:
    error = AegisError("Secure provider credential storage is unavailable")
    error.code = "credential_store_unavailable"
    error.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return error


@router.get("/groq", response_model=ProviderInfoOut)
def groq_status(request: Request) -> ProviderInfoOut:
    try:
        configured = bool(request.app.state.credentials.get(GROQ_CREDENTIAL_NAME))
    except CredentialError as exc:
        raise _unavailable() from exc
    settings = request.app.state.settings
    return ProviderInfoOut(
        name="groq",
        configured=configured,
        egress_enabled=settings.external_egress_enabled,
        endpoint="https://api.groq.com/openai/v1",
        model=settings.groq_model,
    )


@router.put("/groq/credential", status_code=status.HTTP_204_NO_CONTENT)
def set_groq_credential(payload: SetCredentialIn, request: Request) -> Response:
    try:
        request.app.state.credentials.set(
            GROQ_CREDENTIAL_NAME, payload.api_key.get_secret_value()
        )
    except CredentialError as exc:
        raise _unavailable() from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/groq/credential", status_code=status.HTTP_204_NO_CONTENT)
def delete_groq_credential(request: Request) -> Response:
    try:
        request.app.state.credentials.delete(GROQ_CREDENTIAL_NAME)
    except CredentialError as exc:
        raise _unavailable() from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)
