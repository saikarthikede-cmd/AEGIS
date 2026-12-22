"""Optional process-wide outbound-socket guard (test/evidence use only).

When ``AEGIS_BLOCK_OUTBOUND_SOCKETS`` is truthy, this patches the ``socket``
module so that any attempt to open a non-loopback connection raises. The local
loopback HTTP server keeps working (its listening socket is bound before the
guard is installed and loopback connects are allowed), so a packaged sidecar can
be proven to run detection with the network blocked.

This is deliberately small and dependency-free. It is not a security control for
normal operation; it exists so the "no outbound network during detection" claim
can be demonstrated against the real frozen binary without OS firewall rights.
"""

from __future__ import annotations

import ipaddress
import logging
import os
import socket

logger = logging.getLogger(__name__)

_TRUTHY = {"1", "true", "yes", "on"}
_installed = False


def _is_loopback_host(host: object) -> bool:
    if not isinstance(host, str):
        return False
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return host.lower() in {"localhost", ""}


def install_outbound_socket_guard() -> bool:
    """Install the guard if enabled. Returns True when it was installed."""
    global _installed
    if _installed:
        return True
    if os.environ.get("AEGIS_BLOCK_OUTBOUND_SOCKETS", "").strip().lower() not in _TRUTHY:
        return False

    real_connect = socket.socket.connect
    real_connect_ex = socket.socket.connect_ex
    real_sendto = socket.socket.sendto
    real_create_connection = socket.create_connection
    real_getaddrinfo = socket.getaddrinfo

    def _guarded_connect(self, address):  # type: ignore[no-untyped-def]
        if isinstance(address, tuple) and not _is_loopback_host(address[0]):
            raise OSError("outbound network is blocked (AEGIS_BLOCK_OUTBOUND_SOCKETS)")
        return real_connect(self, address)

    def _guarded_connect_ex(self, address):  # type: ignore[no-untyped-def]
        if isinstance(address, tuple) and not _is_loopback_host(address[0]):
            raise OSError("outbound network is blocked (AEGIS_BLOCK_OUTBOUND_SOCKETS)")
        return real_connect_ex(self, address)

    def _guarded_sendto(self, data, *args):  # type: ignore[no-untyped-def]
        address = args[-1] if args else None
        if isinstance(address, tuple) and not _is_loopback_host(address[0]):
            raise OSError("outbound network is blocked (AEGIS_BLOCK_OUTBOUND_SOCKETS)")
        return real_sendto(self, data, *args)

    def _guarded_create_connection(address, *args, **kwargs):  # type: ignore[no-untyped-def]
        if isinstance(address, tuple) and not _is_loopback_host(address[0]):
            raise OSError("outbound network is blocked (AEGIS_BLOCK_OUTBOUND_SOCKETS)")
        return real_create_connection(address, *args, **kwargs)

    def _guarded_getaddrinfo(host, *args, **kwargs):  # type: ignore[no-untyped-def]
        if not _is_loopback_host(host):
            raise OSError("outbound name resolution is blocked (AEGIS_BLOCK_OUTBOUND_SOCKETS)")
        return real_getaddrinfo(host, *args, **kwargs)

    socket.socket.connect = _guarded_connect  # type: ignore[method-assign]
    socket.socket.connect_ex = _guarded_connect_ex  # type: ignore[method-assign]
    socket.socket.sendto = _guarded_sendto  # type: ignore[method-assign]
    socket.create_connection = _guarded_create_connection  # type: ignore[assignment]
    socket.getaddrinfo = _guarded_getaddrinfo  # type: ignore[assignment]
    _installed = True
    logger.warning("outbound socket guard installed (AEGIS_BLOCK_OUTBOUND_SOCKETS)")
    return True
