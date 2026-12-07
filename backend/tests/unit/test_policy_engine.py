"""Unit tests: policy engine rule matrix and default-deny behaviour."""

from __future__ import annotations

from app.policy_engine import engine
from app.policy_engine.contracts import Classification, Decision, DisclosureRequest


def _req(**overrides: object) -> DisclosureRequest:
    base = dict(
        mode="controlled_external",
        classification=Classification.INTERNAL,
        provider="groq",
        agent="security_analysis",
        task="review",
        payload_hash="a" * 64,
        approval_hash="a" * 64,
        policy_version=engine.POLICY_VERSION,
        sanitized=True,
        has_residual_secrets=False,
    )
    base.update(overrides)
    return DisclosureRequest(**base)  # type: ignore[arg-type]


def test_happy_path_allows() -> None:
    decision = engine.evaluate(_req())
    assert decision.decision is Decision.ALLOW
    assert decision.allowed is True
    assert "R10_allow" in decision.matched_rules


def test_default_deny_on_bare_request() -> None:
    # A request with nothing set must be denied (fails closed).
    decision = engine.evaluate(
        DisclosureRequest(
            mode="controlled_external",
            classification=Classification.PROTECTED,
            provider=None,
            agent=None,
            task=None,
            payload_hash=None,
            approval_hash=None,
            policy_version=engine.POLICY_VERSION,
        )
    )
    assert decision.decision is Decision.DENY
    assert decision.allowed is False


def test_strict_local_always_denies() -> None:
    decision = engine.evaluate(_req(mode="strict_local"))
    assert decision.decision is Decision.DENY
    assert "R1_strict_local" in decision.matched_rules


def test_unknown_mode_denies() -> None:
    assert engine.evaluate(_req(mode="weird")).decision is Decision.DENY


def test_residual_secrets_block() -> None:
    decision = engine.evaluate(_req(has_residual_secrets=True))
    assert decision.decision is Decision.DENY
    assert "R3_no_residual_secrets" in decision.matched_rules


def test_unsanitized_blocked() -> None:
    assert engine.evaluate(_req(sanitized=False)).decision is Decision.DENY


def test_protected_classification_blocked() -> None:
    decision = engine.evaluate(_req(classification=Classification.PROTECTED))
    assert decision.decision is Decision.DENY
    assert "R5_protected" in decision.matched_rules


def test_public_and_internal_allowed() -> None:
    assert engine.evaluate(_req(classification=Classification.PUBLIC)).allowed
    assert engine.evaluate(_req(classification=Classification.INTERNAL)).allowed


def test_provider_must_be_allowlisted() -> None:
    assert engine.evaluate(_req(provider=None)).decision is Decision.DENY
    assert engine.evaluate(_req(provider="evil")).decision is Decision.DENY
    assert engine.evaluate(_req(provider="groq")).allowed


def test_agent_must_be_allowlisted() -> None:
    assert engine.evaluate(_req(agent=None)).decision is Decision.DENY
    assert engine.evaluate(_req(agent="rogue")).decision is Decision.DENY
    assert engine.evaluate(_req(agent="architecture_analysis")).allowed


def test_task_required() -> None:
    assert engine.evaluate(_req(task=None)).decision is Decision.DENY


def test_approval_required_and_must_match() -> None:
    assert engine.evaluate(_req(approval_hash=None)).decision is Decision.DENY
    assert engine.evaluate(_req(payload_hash=None)).decision is Decision.DENY
    decision = engine.evaluate(_req(approval_hash="b" * 64))
    assert decision.decision is Decision.DENY
    assert "R9_approval" in decision.matched_rules


def test_policy_version_mismatch_denies() -> None:
    decision = engine.evaluate(_req(policy_version="0"))
    assert decision.decision is Decision.DENY
    assert "R0_policy_version" in decision.matched_rules


def test_decision_is_deterministic() -> None:
    request = _req()
    assert engine.evaluate(request) == engine.evaluate(request)


def test_canonical_payload_hash_is_sha256_of_bytes() -> None:
    import hashlib

    payload = b"exact bytes"
    assert engine.canonical_payload_hash(payload) == hashlib.sha256(payload).hexdigest()
