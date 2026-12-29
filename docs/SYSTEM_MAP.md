# SYSTEM_MAP — AEGIS (review baseline)

> **Point-in-time snapshot, measured 2026-12-04.** This review artifact is historical, not
> the current release-status source. Test counts, frontend route coverage and bundle sizes
> below describe that review snapshot. Current tested status: 596 backend tests and 80
> frontend tests (verified 2026-12-29 on `release/v1.2`); consult
> `docs/IMPLEMENTATION_STATUS.md` and rerun checks before release.

> Produced by a principal-engineer review board. Every claim below is labelled
> **VERIFIED** (I ran it or read the file), **INFERRED** (reasoned from evidence),
> or **UNKNOWN**. No file, function, metric or test result is invented.

## 1. What the system is

- **App:** AEGIS — privacy-preserving AI context orchestration platform. A
  local-first Windows desktop app that lets a user use external AI models without
  handing them unrestricted access to confidential material. (VERIFIED: `README.md`)
- **Stack:** Python 3.13 / FastAPI / SQLAlchemy 2 / Alembic / SQLite (metadata only),
  AES-256-GCM + DPAPI encrypted blob store, FAISS + FastEmbed (ONNX, CPU) local
  retrieval, React 19 + TypeScript + Vite UI, Tauri 2 (Rust) desktop shell, four
  OpenAI-compatible provider adapters (Groq, Gemini, OpenRouter, OpenAI) that are
  **dormant by default**.
  (VERIFIED: `pyproject.toml`, `frontend/package.json`, `frontend/src-tauri/Cargo.toml`)
- **Repo / run:** From the repository root, run `scripts\setup.ps1`;
  checks `scripts\test.ps1`; dev `scripts\dev.ps1`. (VERIFIED: `README.md`)
- **"Production" for this system:** single-user Windows 11 desktop, loopback-only
  backend, no multi-tenancy, no SLOs stated. It is explicitly a **prototype, not a
  certified security product** (VERIFIED: `README.md`, `KNOWN_LIMITATIONS.md`).

## 2. Inventory

### Backend modules and entry points (VERIFIED: file tree)
- Entry: `backend/app/__main__.py` (uvicorn; packaged sidecar entry point).
- App factory: `backend/app/main.py` (`create_app`), lifecycle `backend/app/core/lifecycle.py`.
- `workspace/` — CRUD + soft delete; `document_engine/` — upload validation,
  parsers (PDF/DOCX/TXT) run in spawned child processes with hard wall-clock timeout,
  structure-aware chunking; `local_intelligence/` — FastEmbed embeddings, FAISS index,
  context assembly; `privacy_engine/` — detectors, redaction/tokenization, encrypted
  token map; `policy_engine/` — deterministic default-deny disclosure policy (R0–R11);
  `provider_gateway/` — the single egress path, approvals, credentials, result broker;
  `audit_engine/` — hash-chained metadata audit log + cumulative disclosure ledger;
  `encrypted_storage/` — AES-GCM blobs, HKDF keys, DPAPI keyring.

### Routes / APIs (VERIFIED: `backend/app/api/routes/*`, all under `/api/v1`)
| Router | Endpoints |
|---|---|
| health | `GET /health` (unauthenticated) |
| workspaces | `POST/GET/GET{id}/PATCH{id}/DELETE{id} /workspaces` |
| documents | `POST/GET /workspaces/{id}/documents`, `POST {doc}/parse`, `GET {doc}/content`, `GET {doc}/chunks`, `GET/DELETE {doc}` |
| intelligence | `GET /model`, `POST /index`, `POST /search`, `POST /context` |
| privacy | `POST {doc}/privacy/scan`, `POST {doc}/privacy/sanitize`, `GET {doc}/privacy/sanitized`, `GET {doc}/privacy/report`, `POST /workspaces/{id}/privacy/reveal`, `GET /privacy/name-detection-status` |
| policy | `GET /policies`, `POST /policies/evaluate` (dry run) |
| approvals | `POST /desktop-key`, `POST /preview`, `POST {id}/approve`, `POST {id}/execute`, `POST {id}/reject` |
| providers | `GET /providers`, `GET /providers/{name}`, `PUT/DELETE /providers/{name}/credential`, `PUT /providers/{name}/model` |
| company-terms | `GET/POST /company-terms`, `POST /company-terms/import`, `POST /company-terms/remove` |
| egress | `GET /egress`, `POST /egress/challenge`, `POST /egress/enable`, `POST /egress/disable` |
| results | `GET /workspaces/{id}/results/{result_id}` (`?restore=true` restores payload tokens only) |
| audit | `GET /audit/events`, `GET /audit/verify`, `GET /audit/disclosures` (cumulative disclosure ledger) |
| diagnostics | `GET /diagnostics` (local-only redacted bundle) |

### Data stores / schema (VERIFIED: `backend/migrations/versions/0001..0008`)
- SQLite `%LOCALAPPDATA%\AEGIS\aegis.db` — **metadata only** (workspaces, documents,
  approvals, audit events, alembic_version). Content/chunks/embeddings/token maps/
  results live in the encrypted blob store. WAL mode, `foreign_keys=ON`,
  `BEGIN IMMEDIATE` per transaction (added by this review).
- Blob store `%LOCALAPPDATA%\AEGIS\blobs\<workspace-id>\` — AES-256-GCM, per-workspace
  HKDF keys, AAD binds workspace+blob id.
- Keyring `%LOCALAPPDATA%\AEGIS\secrets\` — master key + API token wrapped with DPAPI.

### Background jobs / queues
- **None.** All work is synchronous request handling. No queue, no scheduler.
  (VERIFIED: grep for `while`/`range`/retry found no job runner.)

### External dependencies (VERIFIED: `pyproject.toml`, `requirements.lock`, `package.json`)
- Python: fastapi, uvicorn, pydantic, sqlalchemy, alembic, cryptography, httpx,
  python-multipart, pypdf, python-docx, fastembed, faiss-cpu. Dev: pytest, ruff,
  pip-audit. Packaging: pyinstaller.
- Node: react, react-dom, react-router-dom, @tauri-apps/api; dev tooling vite/vitest.
- Rust: tauri 2, ed25519-dalek, base64, rand_core, serde_json.
- Runtime network: only the provider adapters (Groq, Google Gemini, OpenRouter, OpenAI), each an allowlisted fixed host, disabled by default.

### Secrets / env vars (VERIFIED: `backend/app/config.py`, `.env.example`)
`AEGIS_*`: environment, operating_mode, host, port, data_dir, dev_mode, log_level,
embedding_model(+cache), external_egress_enabled, groq_model, groq_reasoning_effort,
max_upload_mb, extra_origins, allow_non_loopback_bind, allow_file_key.
Packaged shell injects `AEGIS_API_TOKEN` (ephemeral) and forces production/strict-local.

### Auth
- Per-install bearer token (DPAPI-stored; ephemeral per-launch in packaged builds),
  checked with `hmac.compare_digest`; all `/api/v1` except `/health` require it.
  Host-header loopback allowlist (DNS-rebinding), strict CORS allowlist.
  (VERIFIED: `api/dependencies.py`, `main.py`.)

### Guardrail / validation layers
- Upload type sniffing from bytes, size cap, filename sanitisation, SHA-256 dedupe.
- Deterministic default-deny policy engine (R0–R11), Strict Local Mode.
- Local PII/secret detection + irreversible redaction / reversible tokenization.
- Exact-payload preview, Ed25519 Tauri approval (single-use, expiring, hash-bound),
  single gateway with exact-bytes binding; egress disabled by default.
- Response validation flags leaks/injection in provider output.

## 3. Architecture and data/control flow

```mermaid
flowchart TD
  UI["React + TS (Tauri WebView)"] -- "HTTP loopback + X-AEGIS-Token" --> API["FastAPI /api/v1"]
  Tauri["Tauri 2 shell (Rust)"] -- "spawns + env token" --> API
  Tauri -- "Ed25519 sign challenge (native confirm)" --> API

  subgraph Backend
    API --> WS["workspace / document / privacy / policy services"]
    WS --> DB[("SQLite metadata (Alembic)")]
    WS --> BLOB[("Encrypted blobs AES-256-GCM")]
    WS --> IDX[("FAISS index (encrypted)")]
    API --> GATE["provider gateway (only egress)"]
    GATE --> POL["policy engine (default deny)"]
    GATE --> APP["approval verify (Ed25519, single-use)"]
    GATE --> CRED["Windows Credential Manager"]
    GATE --> AUD["audit hash chain"]
  end

  GATE -- "only if egress enabled + approved" --> GROQ["Groq (HTTPS, allowlisted)"]
  KEY["DPAPI keyring (master key)"] --> BLOB
  KEY --> IDX
```

Control flow of a disclosure: retrieve → assemble → detect → sanitize (tokenize/
redact) → re-detect residual secrets → policy evaluate → persist encrypted preview →
human Tauri signature → gateway re-runs policy on exact bytes + verifies approval +
reads credential → transmit once → validate/store response. (VERIFIED: `preview_service.py`,
`gateway.py`, `execution.py`.)

## 4. Top 10 critical user journeys (VERIFIED by reading routes/services; E2E covers most)

1. Launch app → shell starts sidecar → token handshake → `/health` ok.
2. Create a workspace (mode + classification).
3. Upload a document (validate → encrypt original → audit).
4. Parse a document (PDF/DOCX/TXT → encrypted extraction + chunks).
5. Build the workspace index (embed + FAISS, encrypted artifact).
6. Semantic search / assemble context with provenance.
7. Privacy scan a document (metadata-only report).
8. Sanitize a document (redact secrets, tokenize PII, encrypted token map).
9. Policy dry-run and create an exact sanitized preview (pending approval).
10. Tauri-signed approval → execute (dormant/`503` by default) → brokered result;
    delete document/workspace → destroy blobs + revoke approvals.

## 5. Baseline (measured on this machine, 2026-12-04)

| Check | Command | Result |
|---|---|---|
| Backend tests | `.venv\Scripts\python -m pytest` | **255 passed** (historical 2026-12-04 snapshot; current suite re-run 2026-12-07: 264 passed) |
| Backend coverage | `pytest --cov=backend/app` | **88%** total (VERIFIED) |
| Lint | `ruff check backend` | clean (VERIFIED) |
| Frontend typecheck | `npm run typecheck` | clean (VERIFIED) |
| Frontend tests | `npm run test` | **12 passed** (historical 2026-12-04 snapshot; current suite re-run 2026-12-07: 19 passed) |
| Frontend build | `npm run build` | built (~303 kB js / 95 kB gz) (VERIFIED) |
| Rust shell | `cargo check --locked` | Finished (VERIFIED) |
| Python vuln scan | `pip_audit` | no known vulns (VERIFIED) |
| npm audit (prod) | `npm audit --omit=dev` | 0 vulnerabilities (VERIFIED) |
| Local benchmark (stub embedder) | `scripts\benchmark.py` | create 5.4 ms, upload 12 ms, parse 34 ms, sanitize 35 ms, index 40 ms, search 7 ms (VERIFIED) |

Baseline at review start was 236 backend tests; a prior review added regression
 tests. The final 2026-12-04 audit snapshot re-verified **255 passed** with 88% coverage.
These are historical measurements, not current counts; current local run on 2026-12-29:
596 backend tests, 80 frontend tests, 88.38% backend coverage (`release/v1.2`).

## 6. Known gaps carried into this review (from the repo's own docs, VERIFIED)
- SQLite not encrypted; DPAPI user-bound not hardware-bound; secure delete best-effort.
- Backup/restore and key rotation exist via the `aegis-backup` CLI (Windows-only, operator-driven); there is no automatic/scheduled backup. The cumulative disclosure ledger (R11) is implemented and exposes metadata-only records; it does not remotely anchor the audit chain.
- Parsers run in a spawned child process with a hard timeout; the child has the same user privileges and no OS-enforced memory cap. OCR is not implemented; embedding model English-only.
- Detection is pattern-based, not exhaustive; approval channel per-process.
- `pip-audit` advisory in CI; local API rate limiting exists (per-process, not an internet-edge WAF); Playwright UI suite is present.
