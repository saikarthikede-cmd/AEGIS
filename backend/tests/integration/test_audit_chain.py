"""Tests for the audit hash chain's tamper evidence."""

from __future__ import annotations

from sqlalchemy import text

from app.audit_engine.service import record_event, verify_chain


def test_chain_verifies_when_untouched(client, app) -> None:
    session = app.state.db.session_factory()
    for index in range(3):
        record_event(session, "test.event", payload={"index": index})
    session.commit()
    assert verify_chain(session) == (True, None)
    session.close()


def test_chain_detects_modified_payload(client, app) -> None:
    session = app.state.db.session_factory()
    record_event(session, "test.event", payload={"index": 0})
    record_event(session, "test.event", payload={"index": 1})
    session.commit()

    session.execute(text("UPDATE audit_events SET payload_json = '{\"index\": 99}' WHERE seq = 1"))
    session.commit()

    ok, bad_seq = verify_chain(session)
    assert ok is False
    assert bad_seq == 1
    session.close()
