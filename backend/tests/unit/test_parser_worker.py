"""Tests for the isolated parser worker."""

from __future__ import annotations

import pytest

from app.document_engine.parser_worker import (
    ParserTimeoutError,
    ParserWorkerError,
    run_parser_isolated,
)


def test_text_parser_runs_in_isolated_worker() -> None:
    result = run_parser_isolated(b"# Heading\nbody", "text/plain", timeout_seconds=10)
    assert result.text == "# Heading\nbody"
    assert len(result.blocks) == 2
    assert result.blocks[0]["heading_level"] == 1


def test_bad_media_type_is_safe_worker_error() -> None:
    with pytest.raises(ParserWorkerError) as exc:
        run_parser_isolated(b"hello", "application/x-unknown", timeout_seconds=10)
    assert exc.value.code == "parser_not_implemented"


def test_worker_timeout_terminates_child() -> None:
    # Process startup itself takes longer than 1 ms, so this exercises the hard
    # timeout/terminate path using a real spawned child without a slow parser.
    with pytest.raises(ParserTimeoutError):
        run_parser_isolated(b"x", "text/plain", timeout_seconds=0.001)
