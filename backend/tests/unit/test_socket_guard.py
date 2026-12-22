"""Tests for the optional outbound-socket guard used in the offline proof."""

from __future__ import annotations

import socket

import pytest

from app.core import socket_guard


def test_guard_is_a_noop_when_disabled(monkeypatch) -> None:
    monkeypatch.delenv("AEGIS_BLOCK_OUTBOUND_SOCKETS", raising=False)
    assert socket_guard.install_outbound_socket_guard() is False


def test_guard_blocks_non_loopback_connections(monkeypatch) -> None:
    monkeypatch.setenv("AEGIS_BLOCK_OUTBOUND_SOCKETS", "1")
    monkeypatch.setattr(socket_guard, "_installed", False)
    original_connect = socket.socket.connect
    original_create = socket.create_connection
    original_getaddrinfo = socket.getaddrinfo
    try:
        assert socket_guard.install_outbound_socket_guard() is True
        with pytest.raises(OSError):
            socket.create_connection(("example.com", 443))
        with pytest.raises(OSError):
            socket.getaddrinfo("example.com", 443)
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            with pytest.raises(OSError):
                sock.connect(("203.0.113.10", 80))
        finally:
            sock.close()
    finally:
        socket.socket.connect = original_connect
        socket.create_connection = original_create
        socket.getaddrinfo = original_getaddrinfo
        monkeypatch.setattr(socket_guard, "_installed", False)


def test_guard_blocks_udp_sendto(monkeypatch) -> None:
    monkeypatch.setenv("AEGIS_BLOCK_OUTBOUND_SOCKETS", "1")
    monkeypatch.setattr(socket_guard, "_installed", False)
    original_sendto = socket.socket.sendto
    try:
        socket_guard.install_outbound_socket_guard()
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            with pytest.raises(OSError):
                sock.sendto(b"probe", ("203.0.113.10", 53))
        finally:
            sock.close()
    finally:
        socket.socket.sendto = original_sendto
        monkeypatch.setattr(socket_guard, "_installed", False)


def test_guard_allows_loopback(monkeypatch) -> None:
    monkeypatch.setenv("AEGIS_BLOCK_OUTBOUND_SOCKETS", "1")
    monkeypatch.setattr(socket_guard, "_installed", False)
    original_getaddrinfo = socket.getaddrinfo
    try:
        socket_guard.install_outbound_socket_guard()
        # Loopback resolution is permitted so the local API still works.
        socket.getaddrinfo("127.0.0.1", 8765)
    finally:
        socket.getaddrinfo = original_getaddrinfo
        monkeypatch.setattr(socket_guard, "_installed", False)
