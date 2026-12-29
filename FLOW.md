# AEGIS — Application Flow and Technical Guide

This guide explains how to set up, run, validate, and package AEGIS, then describes the main technologies and algorithms used in the application.

> **Project status:** AEGIS is a Windows desktop prototype, not a certified security product. The provider gateway defaults to disabled. All 11 current navigation routes have implemented pages; manual desktop/UI verification remains pending. Task history is synchronous execution history, not a live scheduler. Read [Known Limitations](docs/KNOWN_LIMITATIONS.md) before using sensitive data.

## Contents

1. [What the application does](#1-what-the-application-does)
2. [Prerequisites](#2-prerequisites)
3. [Set up the development environment](#3-set-up-the-development-environment)
4. [Run AEGIS in development](#4-run-aegis-in-development)
5. [Run the packaged desktop application](#5-run-the-packaged-desktop-application)
6. [Application data flow](#6-application-data-flow)
7. [Optional provider smoke test](#7-optional-provider-smoke-test-g4)
8. [Tests and troubleshooting](#8-tests-and-troubleshooting)
9. [Main technologies](#9-main-technologies)
10. [Main algorithms](#10-main-algorithms)
11. [Data locations and cleanup](#11-data-locations-and-cleanup)

---

## 1. What the application does

AEGIS is a local-first desktop application that organizes workspace documents and prepares privacy-filtered context for AI analysis. Its intended boundary is:

- Original documents, extracted text, indexes, and token mappings remain local and encrypted at rest.
- Retrieval and privacy analysis happen locally.
- A deterministic policy engine decides whether a proposed disclosure is eligible.
- An external request, when deliberately enabled, must pass through one gateway and require approval bound to the exact payload bytes.
- Provider responses are untrusted, inspected, and stored encrypted. They are suggestions, not verified facts or executable instructions.

**Default behavior:** external egress is off (`AEGIS_EXTERNAL_EGRESS_ENABLED=false`). The packaged app starts with sending off and any user can switch it on in Settings after a native confirmation. Sending requires Controlled external mode, a non-Protected workspace, a fresh signed approval and a separate send action. Multiple providers are supported (Groq, Gemini, OpenRouter, OpenAI). Use synthetic data only.

## 2. Prerequisites

Target platform: Windows 11 x64.

| Tool | Requirement |
|---|---|
| Python | 3.11–3.13 (project was validated with 3.13) |
| Node.js | 20.19 or newer |
| Rust | MSVC toolchain; stable Windows target |
| Visual Studio Build Tools | C++ build tools for Tauri |
| WebView2 | Runtime, normally included with current Windows 11 |

For a packaged build, the PyInstaller sidecar is a Windows x64 build artifact. The NSIS installer is a prototype and is not code-signed or G5 release-approved.

## 3. Set up the development environment

Open PowerShell in the repository root:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
```

Setup creates `.venv`, installs the Python and frontend dependencies, and generates the app icons. Then run the checks:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\test.ps1
```

Current verified test baseline: **596 backend tests** and **80 frontend unit tests**, plus **12 mocked Playwright E2E and 4 real-backend UI integration E2E** (axe accessibility on all 12 routes); Ruff, ESLint, TypeScript check and production build pass. The full `scripts/test.ps1` also checks Rust and dependency audits. A Starlette/httpx deprecation warning may appear; it is not a test failure.

### Optional: provision the local embedding model

Semantic search requires the pinned FastEmbed model. AEGIS does not download model weights implicitly at runtime. For a source checkout, provision the model before indexing.

```powershell
.\.venv\Scripts\aegis-provision-embedding-model.exe --download
```

The model is stored below the AEGIS data directory, hash-verified, and loaded offline afterward. Without it, local APIs that require embeddings report that the model is unavailable. The packaging script verifies the model snapshot and bundles it with the desktop installer for offline use.

## 4. Run AEGIS in development

Start the development backend, Vite server, and Tauri window together:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\dev.ps1
```

The script starts the loopback backend, waits for health, passes a development token to the Vite webview, then launches Tauri. Closing the desktop app stops the backend process tree.

The development backend is available at `http://127.0.0.1:8765`. Health is unauthenticated:

```powershell
Invoke-RestMethod http://127.0.0.1:8765/api/v1/health
```

All other API routes require the local token. Development mode writes a plaintext token at `%LOCALAPPDATA%\AEGIS\secrets\dev_token.txt` so the Vite development webview can authenticate. This is a development convenience and should not be used on shared/untrusted accounts or treated as a production secret-storage pattern.

### Current desktop UI status

The desktop UI has implemented pages for all 12 current routes. Manual desktop verification
is still pending; the backend workflows are covered by API/integration tests. Task Monitor
shows persisted synchronous execution attempts (not an asynchronous scheduler). Results
opens encrypted brokered content only after the user selects an item.

## 5. Run the packaged desktop application

Build the Windows x64 sidecar and NSIS installer:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\package.ps1
```

The script builds the backend with PyInstaller, then builds the frontend and Tauri installer. The output is normally:

```text
frontend\src-tauri\target\release\bundle\nsis\AEGIS_1.2.0_x64-setup.exe
```

Install/launch/authenticate/uninstall smoke test in an isolated per-user temporary folder:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\smoke_installer.ps1
```

This script checks health, verifies unauthenticated API access gets `401`, confirms no plaintext dev token was written, uninstalls the app, and removes its isolated test data. It does not use the normal `%LOCALAPPDATA%\AEGIS` database.

In a packaged launch, Tauri starts the backend sidecar and passes a fresh per-launch API token through process memory. The token is not saved to disk. The shell waits for an authenticated readiness check before making the token available to the webview.

## 6. Application data flow

The conceptual AEGIS workflow is:

```text
Create workspace
      ↓
Upload document (PDF, DOCX, or TXT)
      ↓
Validate bytes/type/size and encrypt original
      ↓
Parse locally → retain provenance → create hierarchical chunks
      ↓
Use bundled model or provision it for development → build local encrypted FAISS index
      ↓
Search locally → assemble task-scoped context with source references
      ↓
Detect sensitive spans → redact secrets / tokenize selected PII
      ↓
Evaluate deterministic default-deny disclosure policy
      ↓
Review the sanitized question, SOURCES block and exact payload hash locally
      ↓
Tauri native approval signs the challenge for that exact payload
      ↓
If egress is explicitly enabled: gateway rechecks policy/hash/approval
      ↓
Provider response → validation → encrypted result broker → local review
```

Changing the workspace, agent, task or question clears the review. After a send attempt, check Task Monitor and Results before creating a new preview. A timeout can occur after transmission.

The backend workflow tests use synthetic data and a fake embedder. They check that disabled egress blocks execution and that a mock provider receives the approved bytes only once.

```powershell
.\.venv\Scripts\python.exe -m pytest backend\tests\integration\test_e2e_workflow.py -q
```

Important distinctions:

- `max_tokens` on the preview request controls how much **retrieved context** is assembled.
- `completion_tokens` controls the provider's **response budget**.
- `AEGIS_GROQ_REASONING_EFFORT` defaults to `low` for the configured reasoning model so hidden reasoning is less likely to consume the entire completion budget before user-facing content is produced.
- A successful policy preview or approval does not itself transmit anything. The gateway's execute route is the only external-send path.
- A provider response marked `suggested` is still untrusted and must be checked against local source documents.

## 7. Optional provider smoke test (G4)

The owner explicitly authorized one live smoke request. That synthetic smoke completed successfully after the reasoning-effort fix. The helper remains available for a future controlled re-check:

```powershell
# Credential-presence boolean only; it never prints the value.
.\.venv\Scripts\python.exe scripts\smoke_live_provider.py --check

# One synthetic HTTPS request through the full AEGIS gateway.
.\.venv\Scripts\python.exe scripts\smoke_live_provider.py
```

The helper uses a temporary data directory, enables egress only in an in-memory `Settings` object for that run, checks the payload for raw synthetic values, signs a throwaway approval challenge, sends one request, and prints only a bounded response excerpt and metadata-only audit summary. It does **not** change the repository's default egress setting.

The app expects the Windows Credential Manager target name `aegis:provider:groq:api-key` (target naming is case-sensitive in this integration). The Approval Center writes the canonical name. Do not put the key in `.env`, a command argument, source code, or chat. Never print it in a terminal. Revoke the credential in Credential Manager when it is no longer needed.

**Use this only for the explicitly approved synthetic smoke.** The provider receives the prompt and sanitized synthetic payload; rate limits, service availability, provider retention, or model quality are not guaranteed by AEGIS.

## 8. Tests and troubleshooting

Run the full local check script:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\test.ps1
```

Useful focused checks:

```powershell
# Full backend suite
.\.venv\Scripts\python.exe -m pytest backend\tests -q

# Security and end-to-end workflow
.\.venv\Scripts\python.exe -m pytest backend\tests\security backend\tests\integration\test_e2e_workflow.py -q

# Ruff
.\.venv\Scripts\python.exe -m ruff check backend

# Frontend tests/build
Push-Location frontend
npm run typecheck
npm run test
npm run build
Pop-Location

# Rust shell
Push-Location frontend\src-tauri
cargo check --locked
Pop-Location
```

Common issues:

| Symptom | Cause / action |
|---|---|
| Backend health is unreachable | In development, run `scripts\dev.ps1` or `scripts\backend.ps1`; check whether port 8765 is already occupied. |
| Semantic search says model unavailable | Run the explicit model provisioning command in §3. |
| API returns `401` | Use the active dev token or the packaged app's Tauri IPC token; do not put the token in a URL. |
| Provider credential reports missing | Store it using the Approval Center so the expected Credential Manager target name is used. Never show or echo the key. |
| Provider execute returns `503` | Expected while `AEGIS_EXTERNAL_EGRESS_ENABLED=false`; this is fail-closed behavior. |
| Tauri build says Cargo is missing | Add `%USERPROFILE%\.cargo\bin` to the current `PATH`, or open a terminal where Rust is initialized. |

## 9. Main technologies

| Technology | Role in AEGIS |
|---|---|
| **Tauri 2 + Rust** | Thin Windows desktop shell, WebView2 host, native approval dialog, ephemeral signing key, packaged sidecar launcher, and IPC token handoff. |
| **React + TypeScript + Vite** | Desktop user interface and development/build pipeline. Several workflow pages remain placeholders as noted above. |
| **Python + FastAPI + Pydantic** | Local HTTP API, request validation, application services, middleware, and backend-owned policy/security decisions. |
| **SQLite + SQLAlchemy + Alembic** | Workspace/document/approval/audit metadata and versioned schema migrations. Document text and vectors are stored outside SQLite. |
| **Windows DPAPI** | Protects the installation master key and persistent API token for the current Windows user. |
| **`cryptography` / AES-GCM / HKDF** | Authenticated encryption for content blobs and purpose/workspace-separated key derivation. |
| **PyInstaller (onedir)** | Packages the Python runtime and backend dependencies as a Windows sidecar, including the hash-verified embedding model and the offline name-detection model/data files. |
| **FastEmbed / ONNX Runtime** | Local CPU inference for the pinned embedding model after explicit provisioning. |
| **FAISS CPU** | In-memory vector search implementation used to build/query the workspace index; its serialized index artifact is encrypted at rest. |
| **httpx** | HTTPS transport for the fixed, allowlisted provider endpoints (Groq, Google Gemini, OpenRouter, OpenAI). The client disables environment proxy inheritance and redirects. |
| **Ed25519** | Tauri-held private key signs the approval challenge; backend verifies the signature against the registered per-process public key. |

## 10. Main algorithms

### 10.1 Document validation and parsing

1. Content type is inferred from uploaded bytes, not trusted from the filename or browser header.
2. Upload size, file structure, extension consistency, duplicate hash, and format limits are checked before persistence/parsing.
3. Original bytes are encrypted per workspace. PDF, DOCX, and TXT parsing extracts text and provenance locally; unsupported/OCR-only content is not fabricated.

### 10.2 Hierarchical chunking and retrieval

- Parsed text is divided into structure-aware chunks using headings/blocks and configured size/overlap limits. Chunk offsets map back to the source text.
- FastEmbed creates normalized vectors locally. Normalization makes inner-product scores usable as cosine-similarity scores.
- FAISS searches a workspace-specific index. Metadata links each vector row to encrypted chunk text and local provenance.
- Index freshness is checked against active documents; changed/deleted documents cause search to fail closed until reindexing.

### 10.3 Privacy detection and sanitization

- Deterministic regular expressions plus validators/entropy heuristics locate likely PII and secrets. Detection is pattern-based, not exhaustive.
- Secret categories are irreversibly replaced with `[REDACTED:<category>]`.
- Selected reversible PII is replaced by an opaque HMAC-derived `[[AEGIS:TOKEN:…]]`. A per-workspace reverse map is encrypted locally; it is not sent to the provider.
- Sanitization is applied to the assembled context, not only individual source chunks, to catch matches across joins.

### 10.4 Policy and approval binding

- A pure deterministic policy engine evaluates mode, workspace classification, provider/agent allowlists, task, sanitization, residual secrets, policy version, and approval-hash equality. It defaults to deny; Strict Local Mode always denies external disclosure.
- Provider payload JSON is serialized canonically. A SHA-256 digest is computed over the exact UTF-8 bytes used for the preview.
- The backend creates a short-lived pending approval. The Tauri app asks for native confirmation and signs the canonical approval challenge with an ephemeral Ed25519 key.
- At execute time, the gateway recomputes/validates payload bytes and policy, checks approval context/expiry/single-use state, then reads the credential and transmits only the matching bytes. The request is audited and the approval is consumed before network I/O.

### 10.5 Provider response handling

- The selected provider receives only the sanitized task payload, never source filenames, page numbers, chunk IDs, original documents, or the token map.
- `reasoning_effort=low` bounds hidden reasoning for the configured reasoning model; `completion_tokens` is a separate output budget from retrieval/context `max_tokens`.
- Responses are scanned for sensitive-looking values and prompt-injection patterns, then stored encrypted with validation status and metadata. Validation is heuristic; it does not prove factual correctness.

### 10.6 Audit integrity

- Audit records contain event types, identifiers, hashes, counts, and other metadata—not document/prompt contents.
- Each event stores a hash that includes the preceding event's hash. Chain verification detects edits/reordering within the stored chain; it does not prevent a full database rollback by a privileged local user.

## 11. Data locations and cleanup

Default user data root on Windows:

```text
%LOCALAPPDATA%\AEGIS\
  secrets\       DPAPI-wrapped keys and token; plaintext dev token only in dev mode
  aegis.db        SQLite metadata
  blobs\          encrypted per-workspace documents, indexes, reports, previews, results
  models\         explicitly provisioned local embedding model
```

To remove local AEGIS data, close the application first, then remove `%LOCALAPPDATA%\AEGIS`. Deleting the master key makes remaining ciphertext unrecoverable; the encrypted backup below is the supported recovery path. File deletion is best-effort on SSDs; it is not a secure-erasure guarantee.

## 12. Backup, restore and key rotation

Windows-only, operator-driven, and passphrase-protected (AES-256-GCM, PBKDF2-HMAC-SHA256
600k iterations). **Stop AEGIS before running any of these.** Keep the passphrase separate
from the `.aegisbak` file; losing either prevents recovery.

```powershell
# Encrypted backup of metadata + encrypted blobs + wrapped master key
.\.venv\Scripts\aegis-backup.exe export D:\aegis-backups\snapshot.aegisbak

# Restore into a fresh, EMPTY data directory (refuses to overwrite existing data)
.\.venv\Scripts\aegis-backup.exe restore D:\aegis-backups\snapshot.aegisbak --data-dir D:\restore\AEGIS

# Rotate the master key: takes a fresh backup, then re-encrypts every blob
.\.venv\Scripts\aegis-backup.exe rotate --backup D:\aegis-backups\pre-rotation.aegisbak
```

Excluded by design: provider credentials (stay in Windows Credential Manager) and the
embedding model weights (re-provision explicitly). The DPAPI master key is user/machine
bound; the passphrase-protected archive is what makes recovery portable to another user
or machine.

---

**Release note:** G4 has been exercised once with synthetic content, but G5 release approval and Windows code signing remain outstanding. AEGIS remains a prototype and does not provide OS-wide egress controls.
