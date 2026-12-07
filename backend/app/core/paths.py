"""Resource-path resolution for both source and frozen (PyInstaller) runs.

When AEGIS is packaged, the backend runs from a PyInstaller bundle. Data files
such as ``alembic.ini`` and the migration scripts are extracted next to the
executable (``sys._MEIPASS`` for onefile/onedir). In development they live at the
repository root. This module is the single place that distinction is made.
"""

from __future__ import annotations

import sys
from pathlib import Path


def is_frozen() -> bool:
    """True when running inside a PyInstaller bundle."""
    return bool(getattr(sys, "frozen", False))


def resource_root() -> Path:
    """Directory that contains bundled data files (``alembic.ini``, ``migrations``)."""
    if is_frozen():
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            return Path(meipass)
        return Path(sys.executable).resolve().parent
    # backend/app/core/paths.py -> parents[3] == repository root
    return Path(__file__).resolve().parents[3]
