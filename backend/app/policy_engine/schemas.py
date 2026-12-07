"""API schemas for the policy engine."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict


class PolicyInfoOut(BaseModel):
    policy_version: str
    allowed_providers: list[str]
    allowed_agents: list[str]
    default: Literal["deny"] = "deny"


class PolicyEvaluateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    workspace_id: str
    provider: str | None = None
    agent: str | None = None
    task: str | None = None
    payload: str | None = None
    approval_hash: str | None = None
    sanitized: bool = False
    residual_secrets: bool = True


class PolicyEvaluateOut(BaseModel):
    decision: Literal["allow", "deny"]
    allowed: bool
    reason: str
    matched_rules: list[str]
    policy_version: str
    classification: str
    mode: str
    payload_hash: str | None
