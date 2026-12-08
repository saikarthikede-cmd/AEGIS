# Implementation Status

Last updated: 2026-12-08 (verified in this workspace)
This file reflects **tested** reality, not intent. Latest verification: 303 backend tests;
coverage 86.69%; 22 frontend unit tests; Ruff/ESLint clean; frontend typecheck/build clean.
Six mocked Playwright tests and one real-backend UI integration test pass. Lighthouse CI
budgets pass. The final installer was rebuilt and smoke-tested; manual desktop UI verification
and certification/independent pen-test work remain out of scope/pending.

> **Phase numbering:** This project uses the **Master Engineering Directive**
> numbering (Phase 0 = foundation). The repository docs were previously offset by
> one (foundation was labelled "Phase 1"). This file is now aligned to the directive.

## Phase summary

| Phase | Scope | Status |
|---|---|---|
| 0 | Repository, backend, frontend, Tauri shell, encrypted storage, workspaces, audit, health | Complete; desktop launch validated |
| 1 | Documents: upload, parse PDF/DOCX/TXT, metadata, provenance | Complete; current suite 303 backend tests passing |
| 2 | Local intelligence: chunk, fastembed, FAISS, retrieval | Complete; current suite 303 backend tests passing |
| 3 | Privacy engine: detection, redaction, tokenization, policy, Strict Local Mode | Complete; current suite 303 backend tests passing |
| 4 | Provider gateway, approval binding, one real provider, agents | Implemented (egress default OFF); current suite 303 backend tests passing |
| 5 | Integration, security regression suite, packaging, demo | In progress; backend E2E/security, sidecar, installer smoke and benchmark done; G5 pending |
| 6 | User-facing workflow completion | All 11 routes implemented; Playwright E2E + axe pass; manual desktop verification pending |

## Phase 0 — verified items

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
| 16 | Current desktop workflows | All 11 navigation routes render implemented pages; Playwright E2E + axe pass; manual desktop verification pending |
| 17 | Tauri 2 shell configuration and icons | `cargo check` exit 0; `npm run tauri dev` launched a responding window |
| 18 | Automated test suite + CI | 303 backend tests + 22 frontend unit tests; ESLint, Playwright mocked + real-backend E2E, Lighthouse, backend/frontend/Rust checks in CI |

## Post-foundation hardening (2026-12-03)

A review pass closed foundation gaps:

- Added the documented `AEGIS_ALLOW_FILE_KEY` setting (non-Windows dev fallback); the
  `keyring.py` error message previously referenced a variable that did not exist.
- Removed the machine-specific editable path from `requirements.lock` so it is reproducible.
- Added a React error boundary so a render error cannot blank the desktop window.
- Added Vitest + Testing Library with an initial frontend unit suite.
- Added `.github/workflows/ci.yml` (ruff, pytest, pip-audit; typecheck, Vitest, vite build).

## Phase 1 — verified items

| Item | Status | Evidence |
|---|---|---|
| `documents` table + migration `0002_documents` | Done | Alembic; tests run migrations |
| Upload/parse endpoints (multipart) | Done | `POST/GET/DELETE /workspaces/{id}/documents` |
| Content-type detection from bytes (not filename) | Done | Unit + API tests for mismatch/unsupported types |
| Filename sanitisation + size cap + SHA-256 | Done | Validation tests |
| Encrypted original + extracted storage | Done | Per-workspace blob store; delete test |
| TXT parser + line/character provenance | Done | TXT parser unit + parse API tests |
| DOCX parser + paragraph/table provenance | Done | OOXML archive validation + parser unit/API tests |
| PDF parser + page/character provenance | Done | pypdf tests for multi-page, malformed and encrypted PDFs |
| Parse status transitions + audit events | Done | Parse API tests; metadata-only audit payload |
| ZIP expansion/resource limits | Done | DOCX high compression-ratio fixture |
| Structure-aware hierarchical chunking | Done | `chunker.py`; unit + integration tests |
| Duplicate-document handling (on `sha256`) | Done | `409 conflict` default; `allow_duplicate=true` override |
| Heading extraction (Markdown ATX, DOCX styles) | Done | Breadcrumbs cleaned; parser tests |
| Isolated-worker parsing with timeout | Not started | Documented follow-up (T1/T11) |
| OCR for scanned/image-only PDFs | Not started | Reported as empty, not fabricated |

**Known parser limits:** scanned/image-only PDFs yield no extracted text (OCR not included); parsers run in-process, bounded by upload size and format limits but not yet isolated in a worker process. See ADR-005 and KNOWN_LIMITATIONS.

## Phase 2 — verified items

| Item | Status | Evidence |
|---|---|---|
| `local_intelligence/` module: contracts, embeddings, FAISS index, service, context | Done | Unit + integration tests |
| `EmbeddingProvider` protocol + FastEmbed (`bge-small-en-v1.5`, 384-dim, ONNX/CPU) | Done | Real model smoke test; provider unit test |
| Hash-pinned, explicit model provisioning (no implicit download) | Done | `model_provisioning.py`; `aegis-provision-embedding-model` CLI |
| `VectorIndex` protocol + FAISS (`IndexIDMap2` / inner-product, cosine) | Done | `test_vector_index.py` |
| Encrypted, atomic per-workspace index artifact | Done | Ciphertext-on-disk test; framed single-blob commit |
| Semantic search with provenance (page/heading/filename) | Done | Integration + real-model E2E |
| Stale-index detection (added/deleted/edited documents) | Done | `workspace_index_stale` tests |
| Workspace isolation of index/search | Done | Cross-workspace test |
| Context assembly with real tokenizer budget + dedupe + source refs | Done | `test_embeddings_context.py` |
| Endpoints: `/intelligence/model|index|search|context` | Done | `test_intelligence_api.py` |
| Index destroyed on workspace delete | Done | `test_workspace_delete_destroys_encrypted_index` |

**Model provisioning note:** weights are downloaded only via the explicit
`aegis-provision-embedding-model --download` command, verified against a hash
manifest, and loaded offline (`specific_model_path` + `local_files_only=True`).
Runtime never fetches models implicitly.

**Known limits:** index is rebuilt per workspace (no incremental add yet); the
embedding model is English-only; searched text is returned only through the
authenticated local API. See ADR-006 and KNOWN_LIMITATIONS.

## Phase 6 — user-facing workflow completion (in progress)

The desktop UI is connected to local APIs across Phases 1–4. It adds no security-control
changes and does not enable or invoke provider transmission by itself. Manual UI
verification remains pending.

| Item | Status |
|---|---|
| Documents screen: upload, parse, list, inspect extracted text/chunks, delete | Implemented; manual verification pending |
| Intelligence screen: model status, index build, search, context | Implemented; model-dependent manual verification pending |
| Privacy Center: scan report + sanitize | Implemented; behavior review pending |
| Audit Center: event review + chain verify | Implemented; manual verification pending |
| Agent Manager: fixed registry (names/descriptions only) | Implemented; backend endpoint tests passing |
| Task Monitor: actual execution attempts | Implemented; backend endpoint tests passing; synchronous history only |
| Results: metadata index + encrypted detail view | Implemented; endpoint tests cover encrypted result registration/list metadata |
| Execution recording | Implemented; records blocked/completed/failed with safe codes; egress behavior unchanged |
| Backend checks | Passing | 303 backend tests; coverage 86.69% (gate 85%); Ruff clean |
| Frontend checks | Passing | ESLint clean; `tsc --noEmit` + `vite build` clean; 22 frontend unit tests passing |
| Browser UI / accessibility checks | Passing locally | 6 mocked Playwright tests + 1 real-backend integration; axe WCAG 2.1+2.2 AA on all 11 routes |

Task history is created only when an approved execution is attempted. Preview creation
alone creates no task. With external egress disabled, execution is rejected and recorded
as blocked without provider I/O. The database stores task/result metadata only; result
content remains in the workspace encrypted blob store. The task monitor reflects persisted
history, not a live asynchronous scheduler.

## Explicit non-claims

- The NSIS installer includes the backend sidecar and has been smoke-tested after installation in an isolated per-user temp directory (health `ok`; unauthenticated route `401`; app uninstalled and test data cleaned up).
- Packaged launch passes a per-launch API token from Tauri to the backend in memory; the backend does not create a plaintext dev token when `AEGIS_DEV_MODE=false`.
- Strict Local Mode and the default-deny policy engine are implemented; the gateway re-evaluates policy before any transmission.
- No external provider has been contacted in the default build; one synthetic, owner-approved live Groq request was made via `scripts/smoke_live_provider.py` (G4) and egress remains disabled by default.
- Detection is local and pattern-based, not exhaustive.
- New Phase 5 regression tests verify that raw sensitive values and local source metadata do not enter the outbound preview.

## Phase 3 — progress

| Item | Status | Evidence |
|---|---|---|
| Local deterministic detection engine (regex + validators + entropy) | Done | `privacy_engine/detectors.py`; 15+ detector tests |
| Detection precision/recall on labelled corpus | Done | 1.000 / 1.000 on the built-in corpus; 0 false positives on clean text |
| Encrypted, metadata-only privacy reports | Done | Report stores spans/categories only; never raw values |
| `POST .../privacy/scan`, `GET .../privacy/report` endpoints | Done | Integration + API tests |
| Classification tiers (Protected/Internal/Public) + approval model | Design recorded | ADR-007 |
| Irreversible redaction of secrets | Done | `sanitizer.py`; redaction-irreversibility tests |
| Reversible tokenization + encrypted workspace token map | Done | `tokenmap.py`; HMAC-token, encrypted-map, isolation tests |
| `POST .../privacy/sanitize`, `GET .../privacy/sanitized` endpoints | Done | Integration tests prove no raw values returned |
| Deterministic default-deny policy engine | Done | `policy_engine/engine.py`; rule-matrix tests |
| Strict Local Mode enforcement | Done | R1 blocks disclosure regardless of other inputs |
| Workspace classification (Protected/Internal/Public) | Done | migration `0004`; default `protected` |
| `GET /policies`, `POST /policies/evaluate` (dry run) | Done | Integration + API tests |
| Privacy regression corpus | Partial | Built-in labelled corpus; large real corpus pending |

**Policy engine:** pure, deterministic, default-deny. Rules R0–R10 cover policy
version, Strict Local Mode, mode, residual secrets, sanitization, classification,
provider allowlist, agent allowlist, task, and approval-hash binding. `/policies/evaluate`
is a dry run — it never transmits.

**Sanitization strategy:** secrets (`SECRET_CATEGORIES`) are **irreversibly redacted**
(`[REDACTED:<category>]`); reversible PII (email/phone/private IP) becomes an opaque
`[[AEGIS:TOKEN:<hash>]]` value whose HMAC-derived mapping stays in an **encrypted
workspace-scoped** blob and is never included in the payload. Outbound context uses
`[Source N]` labels; filenames, page numbers and chunk ids stay local.

**Honesty note:** detection is pattern-based and not a guarantee of complete secret
detection. The labelled corpus is small; precision/recall will change on real data.
See ADR-007 and KNOWN_LIMITATIONS.

## Phase 4 — verified items (dormant / fail-closed)

| Item | Status | Evidence |
|---|---|---|
| Groq OpenAI-compatible adapter (allowlisted host only, exact-bytes transmit) | Done | `openai_compatible.py`; mock-transport tests |
| Local gateway (re-runs policy + approval binding before any send) | Done | `gateway.py`; dormant + transmit-once tests |
| Exact-payload preview (retrieve → sanitize → canonical bytes → SHA-256) | Done | `preview_service.py`; API tests |
| Tauri-mediated Ed25519 approval, single-use, expiring, hash-bound | Done | `approval_signatures.py`, Rust commands; signature tests |
| Workspace classification + mode bound into approval | Done | migration `0007`; mismatch rejection test |
| Approvals revoked + preview payloads destroyed on doc/workspace delete | Done | migration `0008`; lifecycle tests |
| Provider credentials in Windows Credential Manager (write-only API) | Done | `credentials.py`, `providers.py` |
| Two agents + result broker + response validation | Done | `orchestrator/agents.py`, `result_broker.py`, `response_validation.py`; live path is `provider_gateway/execution.py` |
| Egress default OFF; execute endpoint fails closed | Done | `AEGIS_EXTERNAL_EGRESS_ENABLED=false`; dormant test |

**Important:** external transmission is **disabled in this build by default**
(`AEGIS_EXTERNAL_EGRESS_ENABLED=false`). It has been exercised once, on synthetic
content, with the owner's explicit G4 approval: `scripts/smoke_live_provider.py`
enabled egress for an isolated run only, made one real HTTPS request to Groq, and the
gateway re-ran policy, verified the signed approval, read the credential from Windows
Credential Manager, and stored the response encrypted. Enabling egress for normal use
still requires (1) `AEGIS_EXTERNAL_EGRESS_ENABLED=true`, (2) a stored provider
credential, (3) a workspace in Controlled External Mode, and (4) a Tauri-signed
approval for the exact payload. This is the G4 boundary.

**Reasoning-model fix:** the first live request exposed that `openai/gpt-oss-20b`
spent the entire completion budget on hidden reasoning and returned empty content
(`finish_reason=length`). AEGIS now sends a bounded `reasoning_effort` (`low` by
default, `AEGIS_GROQ_REASONING_EFFORT`), with an explicit completion-token budget
separate from the context budget; the repeated live request then returned the answer.

## Phase 5 — integration, validation & release (in progress)

| Item | Status | Evidence |
|---|---|---|
| Authenticated end-to-end workflow | ✅ Done | `integration/test_e2e_workflow.py`; local full path through signed approval; execute blocked because egress remains dormant |
| Security regressions: payload leakage + encrypted artifacts | ✅ Done | `security/test_egress_leakage.py` |
| Security regressions: prompt injection + untrusted result validation | ✅ Done | `security/test_prompt_injection.py` |
| Packaged API token lifecycle (ephemeral shell token; no dev token file) | ✅ Done | `security/test_packaged_token.py` |
| PyInstaller onedir sidecar | ✅ Built | `packaging/aegis_backend.spec`; Windows x64; model weights excluded |
| Sidecar smoke test | ✅ Passed | isolated temp data, health/auth, no dev token file; `scripts/smoke_sidecar.ps1` |
| Tauri release sidecar launch + authenticated readiness | ✅ Implemented | `frontend/src-tauri/src/lib.rs`; release compile check |
| Tauri installer build + installed-app smoke | ✅ Passed (rebuilt after reasoning-effort fix) | NSIS x64 63.49 MiB; isolated install health `ok`, unauthenticated API `401`, uninstaller completed; install/data dirs absent afterward |
| Playwright desktop UI suite | ⏭ Deferred by scope decision | backend E2E used; no Playwright/browser installation |
| Local pipeline performance baseline | ✅ Measured | `scripts/benchmark.py`; stub embedder, 3.2 KB synthetic input; see `docs/DEMO.md` |
| Live provider request (G4) | ✅ Passed (one synthetic request) | `scripts/smoke_live_provider.py`; real HTTPS to Groq, policy allow, signed approval, credential from Credential Manager, brokered result, metadata-only audit; raw values absent from payload |

### Phase 5 verification snapshot (2026-12-04; historical)

This section records the count at the time of the Phase 5 run. Current suite counts are
303 backend tests and 22 frontend unit tests, verified 2026-12-08.

- Historical backend tests: 236 passing (219 prior + 17 new Phase 5 tests).
- Frontend tests: 12 passing (9 prior + 3 token retry tests).
- Ruff: clean for `backend`, `scripts/benchmark.py`, and packaging files; pre-existing `scripts/generate_icon.py` lint finding is outside this slice.
- Rust: debug and release `cargo check --locked` pass.
- PyInstaller sidecar: Windows x64 onedir bundle built (~228 MB on disk); isolated smoke passed.
- The **rebuilt** NSIS installer (63.49 MiB; includes the reasoning-effort fix) passed the isolated installed-app smoke: health `ok`, unauthenticated route `401`, uninstall exit code `0`; install and data directories absent afterward.
- Benchmark with deterministic stub embedder (median): workspace create 5.29 ms; upload 10.55 ms; parse 32.19 ms; sanitize 32.32 ms; index build 41.11 ms; search 3.94 ms. Host-local prototype numbers, not performance guarantees.
- No provider call was made by the sidecar/installer smoke; those used synthetic data and temporary storage.
- One owner-approved synthetic live Groq request (G4) succeeded: real HTTPS, policy allow, signed approval, credential from Windows Credential Manager, brokered result (2,201 chars, `suggested`), metadata-only audit, raw synthetic values absent from the payload.


