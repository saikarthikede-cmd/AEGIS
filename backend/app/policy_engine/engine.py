"""Deterministic, default-deny disclosure policy.

Rules are evaluated in order; the first rule that reaches a decision wins. A
request that matches no allow rule is denied. The engine is intentionally simple
and auditable: given the same request and policy version, it always returns the
same decision.
"""

from __future__ import annotations

import hashlib

from app.policy_engine.contracts import (
    Classification,
    Decision,
    DisclosureRequest,
    PolicyDecision,
)

POLICY_VERSION = "2"

# Providers AEGIS is permitted to reach. Adding one requires review (ADR-004)
# and enabling Controlled External Mode. Each maps to a fixed host in
# ``provider_gateway/catalog.py``; the base URL is never taken from the caller.
ALLOWED_PROVIDERS: frozenset[str] = frozenset(
    {"groq", "gemini", "openrouter", "openai"}
)

# Agents permitted to execute a disclosure. Explicit and closed.
ALLOWED_AGENTS: frozenset[str] = frozenset(
    {"architecture_analysis", "security_analysis"}
)


def canonical_payload_hash(payload: bytes) -> str:
    """SHA-256 of the exact bytes that would be transmitted."""
    return hashlib.sha256(payload).hexdigest()


def evaluate(request: DisclosureRequest) -> PolicyDecision:
    """Evaluate a disclosure request. Default deny."""

    def deny(reason: str, *rules: str) -> PolicyDecision:
        return PolicyDecision(
            decision=Decision.DENY,
            allowed=False,
            reason=reason,
            matched_rules=rules,
            policy_version=request.policy_version,
        )

    def allow(reason: str, *rules: str) -> PolicyDecision:
        return PolicyDecision(
            decision=Decision.ALLOW,
            allowed=True,
            reason=reason,
            matched_rules=rules,
            policy_version=request.policy_version,
        )

    # R0: policy version must be current; a stale/unknown version is denied.
    if request.policy_version != POLICY_VERSION:
        return deny("policy_version_mismatch", "R0_policy_version")

    # R1: Strict Local Mode never discloses. Fails closed regardless of other data.
    if request.mode == "strict_local":
        return deny("strict_local_mode_blocks_disclosure", "R1_strict_local")

    # R2: only Controlled External Mode may disclose.
    if request.mode != "controlled_external":
        return deny("mode_not_permitted", "R2_mode")

    # R3: residual secrets block, always.
    if request.has_residual_secrets:
        return deny("residual_secrets_present", "R3_no_residual_secrets")

    # R4: content must have been sanitized.
    if not request.sanitized:
        return deny("payload_not_sanitized", "R4_requires_sanitized")

    # R5: Protected classification is never disclosed externally.
    if request.classification is Classification.PROTECTED:
        return deny("protected_content_not_disclosable", "R5_protected")

    # R6: provider must be allowlisted.
    if not request.provider:
        return deny("provider_required", "R6_provider")
    if request.provider not in ALLOWED_PROVIDERS:
        return deny("provider_not_allowlisted", "R6_provider")

    # R7: agent must be allowlisted.
    if not request.agent:
        return deny("agent_required", "R7_agent")
    if request.agent not in ALLOWED_AGENTS:
        return deny("agent_not_allowlisted", "R7_agent")

    # R8: a task/purpose is required.
    if not request.task:
        return deny("task_required", "R8_task")

    # R9: an approval is required and must bind the exact payload.
    if not request.approval_hash or not request.payload_hash:
        return deny("approval_required", "R9_approval")
    if request.approval_hash != request.payload_hash:
        return deny("approval_payload_mismatch", "R9_approval")

    # R11: anti-mosaic — this disclosure plus the workspace's cumulative allowed
    # total must not exceed the configured bound. Fails closed when a bound is set.
    if (
        request.cumulative_limit_bytes is not None
        and request.cumulative_bytes + max(0, request.payload_bytes)
        > request.cumulative_limit_bytes
    ):
        return deny("cumulative_disclosure_limit_exceeded", "R11_cumulative")

    return allow("all_checks_passed", "R10_allow")
