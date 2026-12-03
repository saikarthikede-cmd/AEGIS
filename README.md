# AEGIS

**Privacy-preserving AI context orchestration platform** — local-first desktop software that lets you use external AI models without handing them unrestricted access to confidential organizational information.

> Status: **Phase 1 foundation complete.** This repository does not yet implement document ingestion, retrieval, privacy detection, policy enforcement or provider communication. See [docs/IMPLEMENTATION_STATUS.md](docs/IMPLEMENTATION_STATUS.md) for the exact, tested state.

---

## What works today

| Capability | State |
|---|---|
| Tauri 2 + React 19 + TypeScript desktop shell | Implemented, builds and launches |
| FastAPI local backend bound to `127.0.0.1` | Implemented, 58 automated tests passing |
| Workspace create / list / rename / delete | Implemented and tested |
| Encrypted blob storage (AES-256-GCM, per-workspace keys) | Implemented and tested |
| Master key custody via Windows DPAPI | Implemented and tested |
| Local API authentication (per-install token) | Implemented and tested |
| Tamper-evident audit hash chain | Implemented and tested |
| Alembic-managed SQLite schema | Implemented and tested |
| Log redaction for credentials and PII | Implemented and tested in unit tests |
| Document parsing, embeddings, retrieval | **Not implemented** (Phase 2–3) |
| PII/secret detection, approvals, gateway, agents | **Not implemented** (Phase 4–7) |

Nothing in this repository is mocked. Screens for unbuilt modules display an explicit "Not implemented" state.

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
- Original documents are never transmitted anywhere in the current build because no provider gateway exists yet.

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
| [KNOWN_LIMITATIONS](docs/KNOWN_LIMITATIONS.md) | Honest gaps and residual risks |
| [IMPLEMENTATION_STATUS](docs/IMPLEMENTATION_STATUS.md) | Exact completion state |
| [CHANGELOG](docs/CHANGELOG.md) | Version history |

## License

Proprietary. All rights reserved. See `LICENSE`.
