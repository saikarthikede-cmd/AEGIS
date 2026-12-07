"""Provider gateway: the single controlled egress path (Phase 4).

Nothing here transmits unless: Controlled External Mode is active, the policy
allows the *exact* payload, and a matching human approval exists. The gateway is
the only module permitted to perform outbound AI requests.
"""
