"""Deterministic disclosure policy: contracts.

The policy engine is a set of **pure functions** over an explicit request model.
It is default-deny, has no side effects, performs no network I/O, and never calls
an LLM. An LLM may later *suggest* sensitivity; it may never *authorize* disclosure
(ADR-007).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class Classification(str, Enum):
    PROTECTED = "protected"
    INTERNAL = "internal"
    PUBLIC = "public"


class Decision(str, Enum):
    ALLOW = "allow"
    DENY = "deny"


@dataclass(frozen=True)
class DisclosureRequest:
    """Everything the policy needs to decide one proposed disclosure.

    ``payload_hash`` is the SHA-256 of the exact canonical bytes that would be
    sent. ``approval_hash`` is the hash the human approved. They must match.
    """

    mode: str
    classification: Classification
    provider: str | None
    agent: str | None
    task: str | None
    payload_hash: str | None
    approval_hash: str | None
    policy_version: str
    sanitized: bool = False
    has_residual_secrets: bool = True
    # R11 (anti-mosaic): size of this disclosure and the workspace's cumulative
    # allowed total so far. A request that would push the total over the limit is
    # denied. ``cumulative_limit_bytes`` None disables the bound.
    payload_bytes: int = 0
    cumulative_bytes: int = 0
    cumulative_limit_bytes: int | None = None


@dataclass(frozen=True)
class PolicyDecision:
    """The deterministic outcome of evaluating a disclosure request."""

    decision: Decision
    allowed: bool
    reason: str
    matched_rules: tuple[str, ...]
    policy_version: str

    def to_dict(self) -> dict[str, object]:
        return {
            "decision": self.decision.value,
            "allowed": self.allowed,
            "reason": self.reason,
            "matched_rules": list(self.matched_rules),
            "policy_version": self.policy_version,
        }
