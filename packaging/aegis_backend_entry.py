"""Frozen entry point for the packaged AEGIS backend sidecar.

Imports the normal ``app`` entry and calls it. Keeping this tiny means the
PyInstaller analysis starts from one predictable module and follows the real
application imports.
"""

from __future__ import annotations

import multiprocessing

from app.__main__ import main

if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()
