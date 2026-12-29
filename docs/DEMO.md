# AEGIS Phase 5 Demo Guide

This is a local-only demonstration. It uses synthetic documents and, with the
default configuration, requires no provider key. Sending is off by default; any
user switches it on in **Settings** after a native confirmation (the single-use signed
challenge is the current control). Leave it off for this demo unless
you intend to send made-up data.

## 1. Run automated validation

```powershell
powershell -ExecutionPolicy Bypass -File scripts\test.ps1
```

This runs backend unit/integration/security tests, Ruff, frontend typecheck/tests/build, and dependency audits. Rust CI runs `cargo check --locked` on Windows.

For the complete backend workflow (upload → parse → chunk → local index/search → privacy scan/sanitize → policy dry-run → exact preview → signed approval → execute blocked by dormant egress), run:

```powershell
.\.venv\Scripts\python.exe -m pytest backend\tests\integration\test_e2e_workflow.py -q
```

The test uses a deterministic fake embedder and a generated Ed25519 test key. It never calls Groq. It asserts the final execute request is blocked with HTTP 503 while egress is off.

## 2. Run the development desktop app

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
powershell -ExecutionPolicy Bypass -File scripts\dev.ps1
```

The dev backend creates its local DPAPI-backed keys under `%LOCALAPPDATA%\AEGIS`; dev mode also writes a plaintext dev token for the webview. Do not use dev mode with shared accounts or real secrets. The Approval Center can create, inspect, approve and (when the user has switched sending on in Settings) send a preview. Approval requires the native desktop confirmation dialog, and the page always states whether sending is currently on or off.

## 3. Smoke-test the packaged backend sidecar

```powershell
powershell -ExecutionPolicy Bypass -File scripts\build_backend.ps1
powershell -ExecutionPolicy Bypass -File scripts\smoke_sidecar.ps1
```

The smoke test uses an isolated data directory under `artifacts\sidecar-smoke`, checks health/authentication, and confirms no dev token file is created. It does not alter `%LOCALAPPDATA%\AEGIS` or contact a provider.

After building the installer (see below), verify the installed application end to end (isolated install, launch, health, auth, uninstall):

```powershell
powershell -ExecutionPolicy Bypass -File scripts\smoke_installer.ps1
```

The NSIS installer build command is:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\package.ps1
```

The v1.2 installer has passed automated isolated-install and sidecar smoke tests (including sockets-blocked offline name/UPI-list detection). A human clean-PC test, native approval-box walkthrough and real provider send remain **pending**; this is not release approval.

## 4. Performance baseline

```powershell
.\.venv\Scripts\python.exe scripts\benchmark.py
```

Recorded on this development host (synthetic ~3.2 KB document; deterministic stub embedder; medians across the script's sample counts):

| Operation | Median |
|---|---:|
| Workspace create | 5.29 ms |
| Document upload | 10.55 ms |
| Document parse | 32.19 ms |
| Privacy sanitize | 32.32 ms |
| Local index build | 41.11 ms |
| Semantic search | 3.94 ms |

These numbers isolate API/storage/chunking/index plumbing from model inference; the embedding model was not provisioned during measurement. They are not production performance claims. Real search latency depends on the local model, CPU, dataset, and document count.

## 5. Explicit non-demo items

- Playwright browser automation: 12 mocked browser tests + 4 real-backend integration tests; axe runs on all 12 routes.
- NSIS installer build + isolated installed-app smoke test are complete. Do not treat this as release approval: the clean-PC human test, native approval-box walkthrough and real provider send are not yet verified by a person.
- The PyInstaller sidecar now bundles the hash-verified local embedding model, so an installed app can index and search offline. Provisioning remains explicit for source checkouts and offline at runtime.

## 6. Live provider smoke (G4 — optional, owner-approved)

The external gateway was validated once with the owner's explicit G4 approval, on synthetic content only:

```powershell
# prints credential_present only; never the value
.\.venv\Scripts\python.exe scripts\smoke_live_provider.py --check

# one real HTTPS request to Groq through the full gateway (egress enabled for this run only)
.\.venv\Scripts\python.exe scripts\smoke_live_provider.py
```

What it proves: the gateway re-runs policy, the Tauri-style Ed25519 approval is verified, the real credential is read from Windows Credential Manager (never printed), the exact sanitized bytes are transmitted, the response is stored encrypted by the broker, and audit events carry metadata only. The repository default stays `AEGIS_EXTERNAL_EGRESS_ENABLED=false`.

Store the credential under the app's canonical name `aegis:provider:groq:api-key` (Windows Credential Manager targets are case-sensitive), either through the Approval Center UI or via the API; a hand-added name will not be found by the app.
