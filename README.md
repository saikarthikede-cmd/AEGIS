# AEGIS

**Privacy-preserving AI context orchestration platform** — local-first desktop software that lets you use external AI models without handing them unrestricted access to confidential organizational information.

> **Status: limited pilot, unsigned; v1.2 — trustworthy detection and one screen.** The full local flow works on one screen (**Ask**): add a document, ask a question, choose where it may go, review the masked payload, approve it, send it, and read the restored answer. Sending is off by default; any user turns it on in **Settings** after a native Windows confirmation, and until then the execute route fails closed. v1.2 adds offline person-name detection (Presidio + bundled spaCy, fail-closed) and Indian-identifier detection (Aadhaar, PAN, GSTIN, IFSC, bank account, UPI, Indian mobile). v1.2 is still for **made-up data only**; the owner's held-out name check is the meaningful generalization test, and the clean-PC test is not yet run by a person. Manual desktop (Tauri) verification remains pending; no certification or independent pen test is claimed. Current verified tests: **597 backend, 80 frontend unit, 12 mocked Playwright E2E, 4 real-backend integration E2E** (2026-12-30, `2e5c0c6`). See [docs/IMPLEMENTATION_STATUS.md](docs/IMPLEMENTATION_STATUS.md).

---

## What works today

| Capability | State |
|---|---|
| Tauri 2 + React 19 + TypeScript desktop shell | Implemented, builds and launches |
| FastAPI local backend bound to `127.0.0.1` | Implemented, 597 backend tests passing |
| Ask: one-screen add → ask → review → approve → send → answer | Implemented (v1.2 D8); unit, mocked browser E2E and real-backend integration E2E pass |
| Workspace create / list / rename / delete | Implemented and tested; UI sets mode and classification with a confirmation when loosening |
| Documents: upload, parse, inspect, delete | Implemented in desktop UI (manual verification pending) |
| Intelligence: model status, index, search, context | Implemented in desktop UI; search model bundled in the installer (manual verification pending) |
| Privacy: scan and sanitize | Implemented in desktop UI (manual verification pending) |
| Send the user's question to the provider | Implemented; question is sanitized and carried before a marked SOURCES block |
| Provider gateway + Tauri-mediated approval (Groq, Gemini, OpenRouter, OpenAI) | Implemented; sending off by default, switched on per user in Settings after a native confirmation |
| Windows x64 PyInstaller backend sidecar | Built and smoke-tested; bundles the verified search model; NSIS installer smoke-tested |
| E2E + leakage/injection regression suite | Implemented and tested |
| Master key custody via Windows DPAPI | Implemented and tested |
| Local API authentication (per-install token) | Implemented and tested |
| Tamper-evident audit hash chain | Implemented and tested |
| Alembic-managed SQLite schema | Implemented and tested |
| Log redaction for credentials and PII | Implemented and tested in unit tests |
| Deterministic policy engine, gateway, agents | Implemented; sending off until a user enables it in Settings |

Nothing in this repository is mocked for storage or crypto. The E2E tests inject a deterministic stub embedder; the full-flow send test also injects an `httpx.MockTransport` for the provider and an in-memory credential store, and never contacts a provider or the network. Those tests are explicit about that boundary.

---

## Architecture in one paragraph

The React UI talks only to a local FastAPI backend over loopback. The backend owns every security decision: it authenticates the desktop client with a per-install token, stores metadata in SQLite, stores content in an encrypted blob store, and records security-relevant actions in a hash-chained audit log. The master key is never written in plaintext; it is wrapped with Windows DPAPI for the current user. Workspace keys are derived from the master key with HKDF, and blob ciphertext is bound to its workspace with associated data, so cross-workspace ciphertext transplants fail authentication.

```
React + TypeScript  ──HTTP (loopback + token)──▶  FastAPI
      ▲                                             │
      └──────────── Tauri 2 shell ──────────────────┘
                                                    │
                        ┌───────────────────────────┼──────────────────────────┐
                        ▼                           ▼                          ▼
                  SQLite metadata            DPAPI keyring              Encrypted blobs
                  (Alembic)                  (master key)               (AES-256-GCM)
```

See [docs/SYSTEM_ARCHITECTURE.md](docs/SYSTEM_ARCHITECTURE.md) for the full logical architecture and [docs/DECISIONS](docs/DECISIONS) for ADRs.

---

## Requirements

- Windows 11 (target), x64
- Python 3.11–3.13 (developed on 3.13.16)
- Node.js ≥ 20.19 (developed on 26.14.0)
- Rust MSVC toolchain + Visual Studio Build Tools (C++ workload) for Tauri
- WebView2 runtime (preinstalled on current Windows 11)

## Quick start

```powershell
# 1. Install dependencies (Python venv, npm packages, app icons)
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1

# 2. Run all checks
powershell -ExecutionPolicy Bypass -File scripts\test.ps1

# 3. Launch backend + desktop app
powershell -ExecutionPolicy Bypass -File scripts\dev.ps1

# 4. (Optional) build + smoke-test the packaged installer
powershell -ExecutionPolicy Bypass -File scripts\package.ps1
powershell -ExecutionPolicy Bypass -File scripts\smoke_installer.ps1
```

Backend only (for browser development):

```powershell
powershell -ExecutionPolicy Bypass -File scripts\backend.ps1
# then, in another terminal:
cd frontend; $env:VITE_AEGIS_TOKEN = (Get-Content "$env:LOCALAPPDATA\AEGIS\secrets\dev_token.txt" -Raw).Trim(); npm run dev
```

## Data locations

| What | Where |
|---|---|
| Master key (DPAPI-wrapped) | `%LOCALAPPDATA%\AEGIS\secrets\master.key.dpapi` |
| API token (DPAPI-wrapped) | `%LOCALAPPDATA%\AEGIS\secrets\api_token.dpapi` |
| Dev token (plaintext, dev builds only) | `%LOCALAPPDATA%\AEGIS\secrets\dev_token.txt` |
| SQLite metadata | `%LOCALAPPDATA%\AEGIS\aegis.db` |
| Encrypted blobs | `%LOCALAPPDATA%\AEGIS\blobs\<workspace-id>\` |

Override with `AEGIS_DATA_DIR`.

## Security summary

- Backend refuses a non-loopback bind address at startup and rejects non-loopback `Host` headers (DNS-rebinding mitigation).
- Strict CORS allowlist for the Tauri and Vite origins.
- Request-size limits enforced before parsing.
- All `/api/v1` routes except `/health` require the local token.
- Secrets are redacted from logs defensively; audit payloads are metadata-only.
- Original documents are never sent by the **default configuration**: sending is off until a user turns it on in **Settings**, which requires a native Windows confirmation of a single-use signed challenge. Even then, each send still requires a workspace in Controlled external mode, a non-Protected classification, a sanitized payload with no residual secrets, and a fresh exact-payload approval. A question typed by the user is sanitized too, and the model is told to treat everything after the SOURCES marker as data.

**AEGIS is a prototype, not a certified security product.** Read [docs/KNOWN_LIMITATIONS.md](docs/KNOWN_LIMITATIONS.md) before relying on it for sensitive material.

## Documentation

| Document | Purpose |
|---|---|
| [PRODUCT_OVERVIEW](docs/PRODUCT_OVERVIEW.md) | Vision, users, principles |
| [PRD](docs/PRD.md) | Functional and non-functional requirements |
| [SYSTEM_ARCHITECTURE](docs/SYSTEM_ARCHITECTURE.md) | Components, boundaries, dependencies |
| [THREAT_MODEL](docs/THREAT_MODEL.md) | Threats, mitigations, residual risk |
| [SECURITY_DESIGN](docs/SECURITY_DESIGN.md) | Implemented controls and their limits |
| [DATA_FLOW](docs/DATA_FLOW.md) | How information moves (and must not move) |
| [API_SPECIFICATION](docs/API_SPECIFICATION.md) | Current HTTP contract |
| [DATABASE_DESIGN](docs/DATABASE_DESIGN.md) | Schema and planned entities |
| [TEST_STRATEGY](docs/TEST_STRATEGY.md) | Test layers and security cases |
| [DEPLOYMENT](docs/DEPLOYMENT.md) | Windows install and build steps |
| [DOCKER](DOCKER.md) | Development-only Docker backend setup |
| [FLOW](FLOW.md) | Step-by-step app runbook, workflow, technologies and algorithms |
| [DEMO](docs/DEMO.md) | Phase 5 local demo and measured baseline |
| [KNOWN_LIMITATIONS](docs/KNOWN_LIMITATIONS.md) | Honest gaps and residual risks |
| [IMPLEMENTATION_STATUS](docs/IMPLEMENTATION_STATUS.md) | Exact completion state |
| [CHANGELOG](docs/CHANGELOG.md) | Version history |
| [PHASE_PLAN](docs/PHASE_PLAN.md) | Canonical phase numbering, status and gates |
| [DECISIONS](docs/DECISIONS) | Architecture decision records (ADR-001…008) |

## Contributors

- [@saikarthikede-cmd](https://github.com/saikarthikede-cmd)

## License

Proprietary. All rights reserved. See `LICENSE`.
