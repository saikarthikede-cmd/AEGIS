"""Module entry point: ``py -m app``."""

from __future__ import annotations

import uvicorn

from app.config import get_settings


def main() -> None:
    settings = get_settings()
    uvicorn.run(
        "app.main:app",
        host=settings.host,
        port=settings.port,
        log_level=settings.log_level.lower(),
        reload=settings.dev_mode,
        app_dir="backend",
    )


if __name__ == "__main__":
    main()
