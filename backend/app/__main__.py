"""Module entry point: ``py -m app``.

Also the entry point of the packaged (PyInstaller) backend sidecar. In that mode
uvicorn must run without the reloader and with an importable app object rather
than a string import, both of which behave poorly under a frozen loader.
"""

from __future__ import annotations

import multiprocessing

import uvicorn

from app.config import get_settings
from app.core.paths import is_frozen


def main() -> None:
    settings = get_settings()
    # Optional, test-only outbound-socket guard so the packaged binary can be
    # proven to run detection with the network blocked. No-op unless the
    # AEGIS_BLOCK_OUTBOUND_SOCKETS environment variable is set.
    from app.core.socket_guard import install_outbound_socket_guard

    install_outbound_socket_guard()
    if is_frozen() or not settings.dev_mode:
        # Import the constructed app directly. In packaged builds the reloader is
        # unavailable and string-based imports can miss frozen hidden modules.
        from app.main import app

        uvicorn.run(
            app,
            host=settings.host,
            port=settings.port,
            log_level=settings.log_level.lower(),
            reload=False,
        )
        return

    uvicorn.run(
        "app.main:app",
        host=settings.host,
        port=settings.port,
        log_level=settings.log_level.lower(),
        reload=True,
        app_dir="backend",
    )


if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()
