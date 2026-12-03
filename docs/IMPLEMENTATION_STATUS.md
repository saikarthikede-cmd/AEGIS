# Implementation Status

Last updated: 2026-12-03
This file reflects **tested** reality, not intent.

## Phase summary

| Phase | Scope | Status |
|---|---|---|
| 0 | Requirements, architecture, threat model, data flow, ADRs | Complete (this documentation set) |
| 1 | Repository, backend, frontend, Tauri shell, encrypted storage, workspaces, audit, health | Complete; desktop launch validated |
| 2 | Documents: upload, parse PDF/DOCX/TXT, metadata, provenance | Not started |
| 3 | Local intelligence: chunk, fastembed, FAISS, retrieval | Not started |
| 4 | Privacy engine: detection, redaction, tokenization, reports | Not started |
| 5 | Context + policy engine, disclosure ledger | Not started |
| 6 | Provider gateway, approval binding, one real provider | Not started |
| 7 | Two agents, orchestration, broker, response validation | Not started |
| 8 | Security regression suite, packaging, demo | Not started |

## Phase 1 — verified items

| # | Item | Evidence |
|---|---|---|
| 1 | Repository structure and tooling | `pyproject.toml`, `frontend/package.json`, lockfile, scripts |
| 2 | Python 3.13 environment | `.venv`, pinned direct dependencies |
| 3 | FastAPI application with versioned routes | `GET /api/v1/health`, `/api/v1/workspaces` |
| 4 | Typed request/response validation | Pydantic schemas; 422 tests |
| 5 | Local API authentication | Token via DPAPI; 401 tests |
| 6 | Host validation and CORS allowlist | Security tests |
| 7 | Request-size limit | 413 test |
| 8 | Security headers + request IDs | Security test |
| 9 | SQLite + Alembic migrations | `0001_initial`; tests run migrations |
| 10 | Workspace CRUD + soft delete | API and service tests |
| 11 | Encrypted blob storage, per-workspace keys | Crypto/blob tests incl. cross-workspace transplant |
| 12 | DPAPI master key custody | Keyring tests incl. corrupt-key fail-closed |
| 13 | Audit hash chain + tamper detection | Audit tests |
| 14 | Log redaction | Logging tests |
| 15 | React app shell, navigation, dashboard, workspaces, settings | `npm run build` succeeds |
| 16 | Honest placeholders for unbuilt modules | Screens labelled "Not implemented" |
| 17 | Tauri 2 shell configuration and icons | `cargo check` exit 0; `npm run tauri dev` launched a responding window |
| 18 | Automated test suite | 56 passing |

## Explicit non-claims

- The packaged installer does not yet include the backend.
- Strict Local Mode is not enforced by a policy engine yet; there is simply no external path.
- No external provider has been contacted.
- No document has been parsed.
- No privacy detection beyond log redaction exists.

## Next recommended phase

**Phase 2 (Document ingestion)** with a security-first parser boundary:
1. Upload validation (type sniffing, size, hash, quarantine).
2. TXT → DOCX → PDF order, with page/section provenance.
3. Encrypted original storage and status lifecycle.
4. Malformed/zip-bomb/oversize fixtures before feature completion.
