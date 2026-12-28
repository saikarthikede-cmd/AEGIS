"""API schemas for provider previews and Tauri-mediated approvals."""

from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field


class RegisterDesktopKeyRequest(BaseModel):
    public_key: str = Field(min_length=40, max_length=64)


class PreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    workspace_id: str
    query: str = Field(min_length=1, max_length=8000)
    provider: str = "groq"
    agent: str
    task: str = Field(min_length=1, max_length=120)
    limit: int = Field(default=8, ge=1, le=30)
    # Context/retrieval token budget (how much local text to assemble).
    max_tokens: int = Field(default=2048, ge=1, le=8192)
    # Model output budget. Kept separate because reasoning models (e.g. gpt-oss)
    # spend completion tokens on hidden reasoning; too small a value yields an
    # empty answer. This is the value bound into the approved payload.
    completion_tokens: int = Field(default=4096, ge=1, le=32768)
    # D6 review-before-sending controls. Extra masks become USER_MARKED findings;
    # unmask lists item ids whose reversible token is left as raw text for this
    # send only. Neither can unmask a secret (there is no token for those).
    extra_masks: list[Annotated[str, Field(min_length=2, max_length=200)]] = Field(
        default_factory=list, max_length=50
    )
    unmask: list[str] = Field(default_factory=list, max_length=200)


class PreviewItemOut(BaseModel):
    """One highlighted item in a preview, built without any raw value."""

    model_config = ConfigDict(extra="forbid")

    id: str
    category: str
    label: str
    action: str  # redacted | tokenized
    count: int
    can_unmask: bool


class PreviewResponse(BaseModel):
    approval_id: str | None
    approval_required: bool
    expires_at: str | None
    provider: str
    model: str
    agent: str
    task: str
    payload_hash: str
    payload: str
    source_refs: list[dict[str, int | str]]
    policy: dict[str, object]
    egress_enabled: bool
    challenge_b64: str | None = None
    items: list[PreviewItemOut] = Field(default_factory=list)
    review: dict[str, object] = Field(default_factory=dict)
    # "Hide this" selections whose text was not found in the payload. Echoed to
    # the local caller only so the UI can say so; never logged or audited.
    unmatched_masks: list[str] = Field(default_factory=list)


class ApproveRequest(BaseModel):
    signature_b64: str = Field(min_length=80, max_length=128)


class ApprovalOut(BaseModel):
    approval_id: str
    decision: str
    expires_at: str
    payload_hash: str
    policy_version: str


class ExecutionOut(BaseModel):
    task_id: str | None = None
    result_id: str
    status: str
    leak_categories: list[str]
    injection_signals: list[str]
    notes: list[str]
