# Deployment and Development

Target: Windows 11 x64. The current build is a **development prototype**; the packaged installer is not yet a self-contained product (see §5).

## 1. Prerequisites

| Tool | Version used | Notes |
|---|---|---|
| Windows | 11 26H2 | WebView2 runtime included |
| Python | 3.13.16 | 3.11–3.13 supported |
| Node.js | 26.14.0 | ≥ 20.19 required by Vite 7 |
| npm | 11.21.3 | Comes with Node |
| Rust | 1.100.1 MSVC | `stable-x86_64-pc-windows-msvc` |
| VS Build Tools | 2022 17.14 | Workload: Desktop development with C++ |
| Git | 2.56 | Optional |

Tauri prerequisites: Rust MSVC toolchain plus MSVC C++ build tools. WebView2 is preinstalled on supported Windows 11 versions.

## 2. First-time setup

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
```

This creates `.venv`, installs backend and frontend dependencies, and generates icons from `scripts/generate_icon.py`.

## 3. Run

Full stack (backend + Vite + Tauri):

```powershell
powershell -ExecutionPolicy Bypass -File scripts\dev.ps1
```

Backend only:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\backend.ps1
```

Browser-only frontend development:

```powershell
# terminal 1
scripts\backend.ps1
# terminal 2
cd frontend
$env:VITE_AEGIS_TOKEN = (Get-Content "$env:LOCALAPPDATA\AEGIS\secrets\dev_token.txt" -Raw).Trim()
npm run dev
```

## 4. Checks

```powershell
powershell -ExecutionPolicy Bypass -File scripts\test.ps1
```

Isolated end-to-end foundation check (own data directory, port 8766):

```powershell
powershell -ExecutionPolicy Bypass -File scripts\validate_foundation.ps1
```

Equivalent manual commands:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m ruff check backend
cd frontend
npm run typecheck
npm run build
cargo check --manifest-path src-tauri/Cargo.toml
```

## 5. Packaging status (important)

`npm run tauri build` produces an NSIS installer, but the current build **does not bundle the Python backend**:

- No PyInstaller sidecar is configured.
- The Tauri shell's `get_api_token` fails closed in release builds by design.
- The installer therefore is not a usable end-to-end product yet.

Bundling the backend as a signed sidecar, provisioning the token in release mode, and smoke-testing the installed artifact are Phase 8 work. This is documented rather than hidden.

## 6. Configuration

Environment variables use the `AEGIS_` prefix (see `.env.example`):

| Variable | Default | Purpose |
|---|---|---|
| `AEGIS_OPERATING_MODE` | `strict_local` | Default workspace mode |
| `AEGIS_HOST` / `AEGIS_PORT` | `127.0.0.1` / `8765` | Bind address; non-loopback hosts abort startup unless explicitly overridden |
| `AEGIS_DATA_DIR` | `%LOCALAPPDATA%\AEGIS` | Data root |
| `AEGIS_DEV_MODE` | `false` | Enables plaintext dev token + reload |
| `AEGIS_MAX_UPLOAD_MB` | `50` | Pre-parse size limit |
| `AEGIS_LOG_LEVEL` | `INFO` | Logging threshold |
| `AEGIS_EXTRA_ORIGINS` | empty | Additional CORS origins |
| `AEGIS_ALLOW_NON_LOOPBACK_BIND` | `false` | Testing escape hatch; required only when hosting on a non-loopback address |

Never commit `.env`. Provider credentials will be stored via OS protection in Phase 6, not in `.env`.

## 7. Uninstall / data removal

1. Stop the app.
2. Delete `%LOCALAPPDATA%\AEGIS` to remove keys, database and blobs.
3. Uninstall the desktop app.

Deleting the master key makes existing ciphertext unrecoverable. That is the intended fail-closed behaviour.

## 8. Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `cargo` not found | PATH not refreshed | Open a new terminal or add `%USERPROFILE%\.cargo\bin` |
| `link.exe` not found | MSVC workload missing | Install VS Build Tools C++ workload |
| Backend unreachable in UI | Backend not started | Run `scripts\dev.ps1` |
| `401 unauthenticated` | Token mismatch | Restart via `scripts\dev.ps1`; delete `secrets\api_token.dpapi` only if acceptable to re-auth |
| Port 5173 in use | Another dev server | Stop it; Vite is pinned to 5173 |
