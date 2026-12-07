"""PyInstaller runtime hook: make std streams safe in a windowed build.

A windowed (``console=False``) frozen executable has ``sys.stdout``, ``sys.stderr``
and ``sys.stdin`` set to ``None`` when launched without console handles. Uvicorn and
the standard logging module write to those streams during startup, so a background
sidecar spawned by the desktop shell would otherwise fail or block before serving.

This hook runs before the application imports. It replaces any missing stream with
one backed by ``os.devnull`` so logging and uvicorn can never crash on a null
stream. It never creates a visible console.
"""

from __future__ import annotations

import contextlib
import os
import sys

for _name in ("stdin", "stdout", "stderr"):
    if getattr(sys, _name, None) is None:
        _flags = os.O_RDONLY if _name == "stdin" else os.O_WRONLY
        _mode = "r" if _name == "stdin" else "w"
        with contextlib.suppress(OSError):
            _fd = os.open(os.devnull, _flags)
            setattr(sys, _name, os.fdopen(_fd, _mode, encoding="utf-8"))
