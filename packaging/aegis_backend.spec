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
# The embedding model weights are bundled so an installed app can build an index
# and search on a machine with no internet. `scripts/build_backend.ps1` fills
# `packaging/model-cache` (via aegis-provision-embedding-model) and hash-verifies
# it before this spec runs; the folder is added to `datas` under `models/fastembed`.
# Runtime never downloads weights; `model_provisioning` remains the only download
# path and always targets the data directory, never this install folder.

import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH).resolve().parent  # repository root (spec lives in packaging/)

datas = [
    (str(ROOT / "alembic.ini"), "."),
    (str(ROOT / "backend" / "migrations"), "migrations"),
]

# Bundle the privacy-engine data files (Indian-name lexicon, name stoplist, UPI
# handles) plus their integrity manifest. These are read from disk relative to the
# module (``Path(__file__)``), so they must ship as data files; they are not part
# of the PYZ archive and PyInstaller does not collect them automatically. A
# missing file is a hard build failure (Part B3), not a warning: shipping without
# the lexicon silently weakens masking.
PRIVACY_DATA = ROOT / "backend" / "app" / "privacy_engine" / "data"
REQUIRED_DATA_FILES = ("indian_names.txt", "name_stoplist.txt", "upi_handles.txt", "aegis-data-manifest.json")
_missing = [name for name in REQUIRED_DATA_FILES if not (PRIVACY_DATA / name).is_file()]
if _missing:
    raise SystemExit(
        f"ERROR: privacy_engine/data is missing required file(s): {', '.join(_missing)}. "
        "The installer would ship without full masking. Run the data manifest build first."
    )
datas.append((str(PRIVACY_DATA), "app/privacy_engine/data"))

# Bundle the provisioned model snapshot (config.effective_embedding_cache finds
# it under sys._MEIPASS/models/fastembed in frozen builds).
MODEL_CACHE = ROOT / "packaging" / "model-cache"
if (MODEL_CACHE / "aegis-model-manifest.json").is_file():
    datas.append((str(MODEL_CACHE), "models/fastembed"))
else:
    print(
        "WARNING: packaging/model-cache has no model manifest; the installer "
        "will not include search weights. Run scripts/build_backend.ps1.",
        file=sys.stderr,
    )

# Bundle the provisioned spaCy name-model snapshot (config.effective_name_model_cache
# finds it under sys._MEIPASS/models/spacy in frozen builds).
NAME_MODEL_CACHE = ROOT / "packaging" / "spacy-model-cache"
if (NAME_MODEL_CACHE / "aegis-name-model-manifest.json").is_file():
    datas.append((str(NAME_MODEL_CACHE), "models/spacy"))
else:
    print(
        "WARNING: packaging/spacy-model-cache has no name-model manifest; the "
        "installer will not include offline name detection. Run "
        "scripts/build_backend.ps1.",
        file=sys.stderr,
    )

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
    # Offline name detection (v1.2 D4.1): Presidio + spaCy and its native stack.
    "presidio_analyzer",
    "presidio_analyzer.predefined_recognizers",
    "spacy",
    "spacy.lang.en",
    "thinc",
    "blis",
    "cymem",
    "preshed",
    "murmurhash",
    "srsly",
    "srsly.msgpack.util",
    "catalogue",
    "confection",
    "weasel",
    "spacy_legacy",
    "spacy_loggers",
]

# FastEmbed and onnxruntime ship package data that their hooks usually collect;
# keep an explicit list so a hook change cannot silently drop it.
try:
    from PyInstaller.utils.hooks import collect_data_files

    datas += collect_data_files("fastembed", include_py_files=False)
except Exception:  # pragma: no cover - best effort, hooks usually cover this
    pass

# spaCy loads its language data and the model's config from package data; collect
# both explicitly so a hook change cannot silently drop them.
try:
    from PyInstaller.utils.hooks import collect_data_files

    datas += collect_data_files("spacy", include_py_files=False)
    datas += collect_data_files("en_core_web_md", include_py_files=False)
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
