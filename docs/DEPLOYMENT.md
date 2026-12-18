# Deployment and Development

Target: Windows 11 x64. The current build is a **development prototype**: the Python backend is packaged as a sidecar and the NSIS installer has passed an isolated install/launch/auth/uninstall smoke test. It is still not code-signed or G5 release-approved (see §5).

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

Bounded local load test (isolated backend, egress off; fails on error-rate/p95 thresholds):

```powershell
powershell -ExecutionPolicy Bypass -File scripts\loadtest.ps1
```

Frontend performance + accessibility budgets (Lighthouse CI on the production build):

```powershell
cd frontend; npm run lighthouse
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

Dependency vulnerability checks:

```powershell
.\.venv\Scripts\python.exe -m pip install pip-audit
.\.venv\Scripts\python.exe -m pip_audit
cd frontend; npm audit
```

## 4b. Local embedding model provisioning (Phase 2+)

Semantic search needs a local embedding model. In a packaged install the model is
bundled (see §5), so search works offline with no extra step. For source
checkouts, provision it once, explicitly:

```powershell
.\.venv\Scripts\aegis-provision-embedding-model.exe --download
```

This fetches the pinned public revision (`Qdrant/bge-small-en-v1.5-onnx-Q`,
MIT, ~66 MB) into `<data_dir>\models\fastembed`, verifies it against a generated
SHA-256 manifest, and writes the manifest. Runtime loads offline
(`specific_model_path` + `local_files_only=True`). Without provisioning and
without a bundled copy, `GET /intelligence/model` reports `available: false` and
search returns `503`.

`config.effective_embedding_cache` resolves the cache in this order: an explicit
`AEGIS_EMBEDDING_MODEL_CACHE`; a provisioned copy in the data directory (it has a
manifest); the bundled copy under `sys._MEIPASS` when frozen (it has a manifest);
otherwise the data-directory path. `model_provisioning` always writes to the data
directory (or the explicit path), never into the install folder.

## 5. Packaging status

The PyInstaller onedir sidecar is built and its isolated API smoke test passes. The Tauri release code bundles and launches it with an ephemeral per-launch API token; the NSIS installer has also been installed and smoke-tested in an isolated per-user directory. This is **not release-approved**: signing, broader install/uninstall coverage, and G5 remain outstanding.

Build the packaged installer with:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\\package.ps1
```

This builds `packaging\\dist\\aegis-backend\\` first and then invokes `npm run tauri build`. `scripts/build_backend.ps1` fills `packaging\\model-cache` with the pinned embedding model (one-time download) and hash-verifies it before packaging, so the installer includes search weights and an installed app can index and search with no internet. Packaged launches start with sending **off**; any user enables it in Settings (see §5b).

### 5b. Sending switch (Settings)

Packaged launches start the backend with external sending **off** (`AEGIS_EGRESS_USER_CONTROLLED=true`, default stored choice off). Any user of the app turns sending **on** from **Settings → External sending**:

1. The backend issues a single-use challenge.
2. The desktop shell shows a native Windows confirmation and signs the challenge with its ephemeral key.
3. The backend verifies the signature, stores the choice in SQLite, and records a metadata-only audit event.

Turning sending **off** is immediate and needs no confirmation. This is a per-user setting, not protection against a user who has administrator rights or who runs the backend by hand; a company-wide lock is planned for a later release. If the app cannot confirm (for example the signature is invalid), sending stays off.

- `scripts/package.ps1` builds the PyInstaller onedir sidecar and then the NSIS installer. `scripts/smoke_installer.ps1` installs it into an isolated per-user directory, verifies health/auth, and uninstalls it.
- `scripts/release.ps1` builds the installer and writes `release/SHA256SUMS.txt` plus `release/release-manifest.json` (commit, size, hash, `signed: false`). Distribute the installer with its checksum; the build is **unsigned**, so Windows SmartScreen warns on first run — that is expected for this limited pilot.
- **Rollback** is documented and tested in `docs/ROLLBACK.md` (`scripts/rollback.ps1` restores a pre-upgrade backup into a fresh directory, boots it, and verifies health + audit-chain integrity).

## 6. Configuration

| Variable | Default | Purpose |
|---|---|---|
| `AEGIS_OPERATING_MODE` | `strict_local` | Default workspace mode |
| `AEGIS_HOST` / `AEGIS_PORT` | `127.0.0.1` / `8765` | Bind address; non-loopback hosts abort startup unless explicitly overridden |
| `AEGIS_DATA_DIR` | `%LOCALAPPDATA%\AEGIS` | Data root |
| `AEGIS_DEV_MODE` | `false` | Enables plaintext dev token + reload (development only) |
| `AEGIS_API_TOKEN` | unset | Packaged Tauri launcher only: ephemeral per-launch token passed to child backend |
| `AEGIS_MAX_UPLOAD_MB` | `50` | Pre-parse size limit |
| `AEGIS_LOG_LEVEL` | `INFO` | Logging threshold |
| `AEGIS_LOG_JSON` | `false` | Emit structured single-line JSON logs (local-only) |
| `AEGIS_RATE_LIMIT_PER_MINUTE` | `1200` | Per-client request cap (0 disables) |
| `AEGIS_RATE_LIMIT_WRITES_PER_MINUTE` | `300` | Per-client mutating-request cap (0 disables) |
| `AEGIS_PARSER_TIMEOUT_SECONDS` | `30` | Parser child-process wall-clock budget (1–120 seconds) |
| `AEGIS_DISCLOSURE_CUMULATIVE_LIMIT_BYTES` | `100000` | R11 per-workspace allowed disclosure cap (0 denies any non-empty disclosure; empty disables) |
| `AEGIS_EXTRA_ORIGINS` | empty | Additional CORS origins |
| `AEGIS_ALLOW_NON_LOOPBACK_BIND` | `false` | Testing escape hatch; required only when hosting on a non-loopback address |
| `AEGIS_ALLOW_FILE_KEY` | `false` | Non-Windows development only: permit a plaintext file-backed keyring |
| `AEGIS_EXTERNAL_EGRESS_ENABLED` | `false` | Enable the provider gateway when sending is **not** user-controlled |
| `AEGIS_EGRESS_USER_CONTROLLED` | `false` | Packaged builds set `true`: the user's Settings choice (default off) governs sending |
| `AEGIS_GROQ_MODEL` | `openai/gpt-oss-20b` | Default Groq model id (overridable per provider in Settings) |
| `AEGIS_GROQ_REASONING_EFFORT` | `low` | Bounded reasoning effort for reasoning models (empty omits the field) |

The `AEGIS_API_TOKEN` environment variable is reserved for the Tauri packaged launcher, which generates a per-process token in memory and passes it to the backend sidecar. Do not set it manually in normal development.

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
| Backend unreachable in UI | Sidecar failed to start or port is occupied | Check `%LOCALAPPDATA%\\AEGIS` and confirm port 8765 is free; packaged sidecar logs go to standard handles when available |
| `401 unauthenticated` | Token mismatch | Restart via `scripts\dev.ps1`; delete `secrets\api_token.dpapi` only if acceptable to re-auth |
| Port 5173 in use | Another dev server | Stop it; Vite is pinned to 5173 |
