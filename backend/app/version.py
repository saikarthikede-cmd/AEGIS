"""Single source of truth for the AEGIS version and build identity.

Every other place that carries a version (``pyproject.toml``,
``frontend/package.json``, ``frontend/src-tauri/Cargo.toml``,
``frontend/src-tauri/tauri.conf.json``, the health response and the Settings
"About" panel) must agree with :data:`__version__`. A test enforces this
(``backend/tests/unit/test_version.py``) so a release can be matched to a build.

The git commit is captured for provenance:

* packaged Tauri builds pass it to the sidecar as ``AEGIS_BUILD_COMMIT``;
* a source checkout falls back to ``git rev-parse`` at import time;
* otherwise the commit is reported as ``"unknown"``.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tomllib
from functools import lru_cache
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]


def _source_version() -> str:
    """Read the canonical project version from the repository pyproject."""
    try:
        project = tomllib.loads((_REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        version = str(project["project"]["version"])
        return version or "unknown"
    except (OSError, KeyError, TypeError, tomllib.TOMLDecodeError):
        return "unknown"


# ``pyproject.toml`` is the canonical version source in source checkouts. A
# packaged Tauri build passes the same version to its sidecar as
# ``AEGIS_BUILD_VERSION`` because the installer has no repository root.
__version__ = os.environ.get("AEGIS_BUILD_VERSION", "").strip() or _source_version()

@lru_cache(maxsize=1)
def build_commit() -> str:
    """Return the short git commit for this build, or ``"unknown"``."""
    baked = os.environ.get("AEGIS_BUILD_COMMIT", "").strip()
    if baked:
        return baked
    if getattr(sys, "frozen", False):
        try:
            from app._build_commit import BUILD_COMMIT

            return BUILD_COMMIT or "unknown"
        except ImportError:
            return "unknown"
    try:
        result = subprocess.run(  # noqa: S603 - fixed arguments, no shell
            ["git", "rev-parse", "--short", "HEAD"],  # noqa: S607
            cwd=_REPO_ROOT,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    commit = result.stdout.strip()
    return commit or "unknown"
