# PyInstaller spec for the AEGIS backend sidecar (Windows x64).
#
# Produces an onedir bundle so startup is fast and native dependencies
# (onnxruntime, faiss, cryptography) sit next to the executable rather than being
# re-extracted on every launch. The whole folder is shipped as a Tauri resource;
# the desktop shell spawns ``aegis-backend.exe`` from it in release builds.
#
# Build with:
#   .\.venv\Scripts\python.exe -m PyInstaller --noconfirm packaging\aegis_backend.spec
#
# The embedding model weights are NOT bundled. They are provisioned explicitly at
# runtime (ADR-002/006); the backend starts and reports the model as unavailable
# until the operator runs `aegis-provision-embedding-model`.

import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH).resolve().parent  # repository root (spec lives in packaging/)

datas = [
    (str(ROOT / "alembic.ini"), "."),
    (str(ROOT / "backend" / "migrations"), "migrations"),
]

hiddenimports = list(collect_submodules("app"))
hiddenimports += [
    # Uvicorn loads these dynamically by string.
    "uvicorn.logging",
    "uvicorn.loops.auto",
    "uvicorn.loops.asyncio",
    "uvicorn.protocols.http.auto",
    "uvicorn.protocols.http.h11_impl",
    "uvicorn.protocols.websockets.auto",
    "uvicorn.lifespan.on",
    "uvicorn.lifespan.off",
    # Alembic + SQLAlchemy dialects.
    "alembic",
    "alembic.runtime.migration",
    "sqlalchemy.dialects.sqlite",
    # Native / binary dependencies.
    "onnxruntime",
    "fastembed",
    "faiss",
    "numpy",
    "pypdf",
    "docx",
    "cryptography",
    "huggingface_hub",
]

# FastEmbed and onnxruntime ship package data that their hooks usually collect;
# keep an explicit list so a hook change cannot silently drop it.
try:
    from PyInstaller.utils.hooks import collect_data_files

    datas += collect_data_files("fastembed", include_py_files=False)
except Exception:  # pragma: no cover - best effort, hooks usually cover this
    pass

a = Analysis(
    [str(ROOT / "packaging" / "aegis_backend_entry.py")],
    pathex=[str(ROOT / "backend")],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[str(ROOT / "packaging" / "rthook_std_streams.py")],
    excludes=["tkinter", "matplotlib", "pytest"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="aegis-backend",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="aegis-backend",
)
