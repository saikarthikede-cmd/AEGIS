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


def test_concurrent_appends_preserve_a_single_hash_chain(client, app) -> None:
    import threading

    workers = 6
    barrier = threading.Barrier(workers)
    errors: list[Exception] = []

    def append_event(index: int) -> None:
        session = app.state.db.session_factory()
        try:
            barrier.wait(timeout=5)
            record_event(session, "concurrent.event", payload={"index": index})
            session.commit()
        except Exception as exc:  # make thread failures visible to the assertion
            errors.append(exc)
        finally:
            session.close()

    threads = [threading.Thread(target=append_event, args=(index,)) for index in range(workers)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=10)

    assert not any(thread.is_alive() for thread in threads), "audit append threads deadlocked"
    assert not errors, errors
    session = app.state.db.session_factory()
    try:
        rows = session.execute(
            text("SELECT COUNT(*) FROM audit_events WHERE event_type = 'concurrent.event'")
        ).scalar_one()
        assert rows == workers
        assert verify_chain(session) == (True, None)
    finally:
        session.close()
