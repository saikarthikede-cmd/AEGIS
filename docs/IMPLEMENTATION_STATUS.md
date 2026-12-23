# Implementation Status

Last updated: 2026-12-21 (v1.1 main-flow release candidate, verified in this workspace)
This file reflects **tested** reality, not intent. Latest verification (2026-12-21, uncommitted working tree based on commit 2189883): **399 backend tests**;
coverage 88.34%; 56 frontend unit tests; Ruff/ESLint clean; frontend typecheck/build clean.
Eleven mocked Playwright tests and one real-backend UI integration test pass. Lighthouse CI
budgets pass. The packaged sidecar was rebuilt with the bundled, hash-verified search
model and passed the isolated smoke test; manual desktop UI verification and
certification/independent pen-test work remain out of scope/pending.

> **v1.1 scope:** the main flow works end-to-end — create a workspace, upload a
> document, build the index, ask a question, review the masked payload, approve
> it, send it, and read the answer. Sending is off by default; any user switches
> it on in **Settings** after a native confirmation. **v1.1 is for made-up data
> only**; name and Indian-identifier detection is v1.2.

> **Phase numbering:** This project uses the **Master Engineering Directive**
> numbering (Phase 0 = foundation). The repository docs were previously offset by
> one (foundation was labelled "Phase 1"). This file is now aligned to the directive.

**Build identity:** Source manifests target **1.1.0** (`pyproject.toml`, `frontend/package.json` + lockfile, Cargo + lockfile, and Tauri config); the backend health response and Settings About panel report the version and commit. The version-agreement and Settings UI tests pass. The packaged 1.1.0 installer embeds the version and commit (the build script generates a build-identity constant for the Tauri shell and bakes the commit into the frozen sidecar); the isolated installed-app smoke test verifies `version=1.1.0 commit=2189883`.

| Phase | Scope | Status |
|---|---|---|
| 0 | Repository, backend, frontend, Tauri shell, encrypted storage, workspaces, audit, health | Complete; desktop launch validated |
| 1 | Documents: upload, parse PDF/DOCX/TXT, metadata, provenance | Complete; current suite 399 backend tests passing |
| 2 | Local intelligence: chunk, fastembed, FAISS, retrieval | Complete; search model bundled in the installer; current suite 399 backend tests passing |
| 3 | Privacy engine: detection, redaction, tokenization, policy, Strict Local Mode | Complete; masked output is not re-detected; current suite 399 backend tests passing |
| 4 | Provider gateway, approval binding, multiple providers, agents | Complete for the main flow (sending default OFF; user-controlled switch in Settings); current suite 399 backend tests passing |
| 5 | Integration, security regression suite, packaging, demo | In progress; backend E2E/security incl. a full mocked send, sidecar + bundled model, installer smoke and benchmark done; G5 pending |
| 6 | User-facing workflow completion | All 11 routes implemented; workspace mode/classification editable; Playwright E2E + axe pass; manual desktop verification pending |
| v1.2 | Detection quality + company word list + one screen | In progress on `release/v1.2` (D1–D5 and D4.1 done; B4a/B4b/B4c done). See the v1.2 progress snapshot. |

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
| 18 | Automated test suite + CI | 399 backend tests + 56 frontend unit tests; ESLint, Playwright mocked + real-backend E2E, Lighthouse, backend/frontend/Rust checks in CI |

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
| Intelligence screen: model status, index build, search, context | Implemented; model bundled in the installer; manual verification pending |
| Privacy Center: scan report + sanitize | Implemented; behavior review pending |
| Approval Center: preview, approve, send, guidance | Implemented; sending follows the user-controlled Settings switch; denial reasons explained in plain language |
| Workspaces: create with mode + classification, edit settings with confirmation | Implemented; UI tests assert the request body |
| Audit Center: event review + chain verify | Implemented; manual verification pending |
| Agent Manager: fixed registry (names/descriptions only) | Implemented; backend endpoint tests passing |
| Task Monitor: actual execution attempts | Implemented; backend endpoint tests passing; synchronous history only |
| Results: metadata index + encrypted detail view | Implemented; endpoint tests cover encrypted result registration/list metadata |
| Execution recording | Implemented; records blocked/completed/failed with safe codes |
| Backend checks | Passing | 399 backend tests; coverage 88.34% (gate 85%); Ruff clean |
| Frontend checks | Passing | ESLint clean; `tsc --noEmit` + `vite build` clean; 56 frontend unit tests passing |
| Browser UI / accessibility checks | Passing locally | 11 mocked Playwright tests + 1 real-backend integration; axe WCAG 2.1+2.2 AA on all 11 routes |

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

## Phase 4 — verified items (sending off by default)

| Item | Status | Evidence |
|---|---|---|
| Groq OpenAI-compatible adapter (allowlisted host only, exact-bytes transmit) | Done | `openai_compatible.py`; mock-transport tests |
| Local gateway (re-runs policy + approval binding before any send) | Done | `gateway.py`; blocked + transmit-once tests |
| Exact-payload preview (retrieve → sanitize → canonical bytes → SHA-256) | Done | `preview_service.py`; API tests |
| User's question carried in the payload (sanitized, before a marked SOURCES block) | Done | `preview_service.build_user_message`; leakage + injection tests |
| Preview enforces R11 size and refuses empty context before approval | Done | `no_matching_content` (422) + cumulative-limit tests |
| Tauri-mediated Ed25519 approval, single-use, expiring, hash-bound | Done | `approval_signatures.py`, Rust commands; signature tests |
| Workspace classification + mode bound into approval | Done | migration `0007`; mismatch rejection test |
| Approvals revoked + preview payloads destroyed on doc/workspace delete | Done | migration `0008`; lifecycle tests |
| Provider credentials in Windows Credential Manager (write-only API) | Done | `credentials.py`, `providers.py`; one key per provider |
| Multiple providers (Groq, Gemini, OpenRouter, OpenAI) | Done | `provider_gateway/catalog.py`; per-provider fixed hosts, models and payload shapes; `policy_engine` allowlist; recognition by key prefix only |
| Two agents + result broker + response validation | Done | `orchestrator/agents.py`, `result_broker.py`, `response_validation.py`; live path is `provider_gateway/execution.py` |
| Sending default OFF; user switch in Settings; execute fails closed | Done | `core/app_settings.py`, `api/routes/egress.py`; native-confirmed single-use challenge; `frontend/src-tauri/src/lib.rs` removes the old registry switch |
| Complete approved send with mocked transport | Done | `test_e2e_workflow.py::test_full_flow_sends_only_approved_sanitized_bytes_with_mock_provider` |

**Important:** sending is **off in this build by default**. Any user turns it on in
**Settings** after a native Windows confirmation (single-use challenge signed by the
desktop shell); the choice is stored locally and governs the gateway. In development
`AEGIS_EGRESS_USER_CONTROLLED=false` means the config flag
`AEGIS_EXTERNAL_EGRESS_ENABLED` applies instead. Even when enabled, a send still
requires (1) a stored provider credential, (2) a workspace in Controlled External
Mode, (3) a non-Protected classification, (4) a sanitized payload with no residual
secrets, and (5) a fresh Tauri-signed approval for the exact
payload. The full-flow test exercises all of this against an `httpx.MockTransport`
and an in-memory credential store — never the real network or the Windows store.

**Reasoning-model fix:** the first live request exposed that `openai/gpt-oss-20b`
spent the entire completion budget on hidden reasoning and returned empty content
(`finish_reason=length`). AEGIS now sends a bounded `reasoning_effort` (`low` by
default, `AEGIS_GROQ_REASONING_EFFORT`), with an explicit completion-token budget
separate from the context budget; the repeated live request then returned the answer.

## Phase 5 — integration, validation & release (in progress)

| Item | Status | Evidence |
|---|---|---|
| Authenticated end-to-end workflow | ✅ Done | `integration/test_e2e_workflow.py`; local full path through signed approval; execute blocked because sending is off by default |
| Full approved send with mocked transport | ✅ Done | `integration/test_e2e_workflow.py::test_full_flow_sends_only_approved_sanitized_bytes_with_mock_provider`; exact bytes, masked values, single-use, audit chain |
| Security regressions: payload leakage + encrypted artifacts | ✅ Done | `security/test_egress_leakage.py` |
| Security regressions: prompt injection + untrusted result validation | ✅ Done | `security/test_prompt_injection.py` |
| Packaged API token lifecycle (ephemeral shell token; no dev token file) | ✅ Done | `security/test_packaged_token.py` |
| PyInstaller onedir sidecar | ✅ Built | `packaging/aegis_backend.spec`; Windows x64; bundles the hash-verified search model |
| Sidecar smoke test | ✅ Passed | isolated temp data, health/auth, no dev token file; `scripts/smoke_sidecar.ps1` |
| Tauri release sidecar launch + authenticated readiness | ✅ Implemented | `frontend/src-tauri/src/lib.rs`; release compile check |
| Tauri installer build + installed-app smoke | ✅ Passed (1.1.0, identity-checked) | NSIS x64 122.5 MiB; isolated install health `ok`, installed build identity `version=1.1.0 commit=2189883`, unauthenticated API `401`, uninstaller completed; install/data dirs absent afterward |
| Playwright browser suite | Passed locally | Eleven mocked tests and one real-backend integration test. Native Tauri verification remains pending. |
| Local pipeline performance baseline | ✅ Measured | `scripts/benchmark.py`; stub embedder, 3.2 KB synthetic input; see `docs/DEMO.md` |
| Live provider request (G4) | ✅ Passed (one synthetic request) | `scripts/smoke_live_provider.py`; real HTTPS to Groq, policy allow, signed approval, credential from Credential Manager, brokered result, metadata-only audit; raw values absent from payload |

### Phase 5 verification snapshot (2026-12-04; historical)

This section records the count at the time of the Phase 5 run. Current suite counts are
399 backend tests and 56 frontend unit tests, verified 2026-12-21 (uncommitted A1 working tree based on commit 2189883).

- Historical backend tests: 236 passing (219 prior + 17 new Phase 5 tests).
- Frontend tests: 12 passing (9 prior + 3 token retry tests).
- Ruff: clean for `backend`, `scripts/benchmark.py`, and packaging files; pre-existing `scripts/generate_icon.py` lint finding is outside this slice.
- Rust: debug and release `cargo check --locked` pass.
- PyInstaller sidecar: Windows x64 onedir bundle built (~228 MB on disk); isolated smoke passed.
- The **rebuilt** NSIS installer (63.49 MiB; includes the reasoning-effort fix) passed the isolated installed-app smoke: health `ok`, unauthenticated route `401`, uninstall exit code `0`; install and data directories absent afterward.
- Benchmark with deterministic stub embedder (median): workspace create 5.29 ms; upload 10.55 ms; parse 32.19 ms; sanitize 32.32 ms; index build 41.11 ms; search 3.94 ms. Host-local prototype numbers, not performance guarantees.
- No provider call was made by the sidecar/installer smoke; those used synthetic data and temporary storage.
- One owner-approved synthetic live Groq request (G4) succeeded: real HTTPS, policy allow, signed approval, credential from Windows Credential Manager, brokered result (2,201 chars, `suggested`), metadata-only audit, raw synthetic values absent from the payload.



## v1.2 progress snapshot (2026-12-22; release/v1.2)

- **D1-D3:** visible made-up corpus grew to 243 rows (68 person, 73 clean). The scorer reports **173/173** sensitive values caught (person **69/69** once D4.1 name detection is enabled) and **1/73** clean samples flagged (`clean-67`, spaCy labels "Settings" a person; within the target of at most 2). Corrected GSTIN state range 01-38, Aadhaar labelled leading 0/1 fallback, hyphenated/leading-digit password identifiers (bounded to avoid regex backtracking), weak-value symbol classes, UPI followed by sentence punctuation, grouped bank accounts, imperative password prose (value must contain a digit or symbol), bracketed country-code phones, and a date near "account" no longer counts as a bank account. Held-out detection quality is not verified.
- **D5:** company words list/add/import/remove routes, encrypted app-level blob, Settings UI, count-only audit events, backup inclusion and master-key rotation support. Import reports skipped-line counts by reason; any list change cancels pending and approved-but-unsent approvals. A 5,000-term/100 KB dense-match probe initially took 11.15 s with a first-word bucket; replaced with a token trie, measured 0.073 s for 4,000 matches. Synthetic terms only.
- **D4.1:** offline person-name detection via Presidio 2.2.366 + spaCy 3.8.21 with a bundled `en_core_web_md` 3.8.0 snapshot, restricted to the `PERSON` entity (only the spaCy recognizer is registered, so no `tldextract` network path is reachable). The snapshot is hash-verified and loaded from disk; missing or tampered model fails closed with plain 503 `name_detection_unavailable`. The owner chose `md` and a separate common-name list. The list is now derived from NVIDIA Nemotron-Personas-India (CC BY 4.0), three sampled `en_IN` shards, all 36 states/UTs; 17,644 tokens. On the visible AEGIS benchmark: **62/69** person recall, split **55/55** names with a list token and **7/13** without. This is not held-out quality. See `docs/NAME_LIST_SOURCE.md`. Packaged md sidecar after build: 453.77 MiB folder, ~452 MiB peak RSS, ~7.1s launch-to-scan; offline socket-blocked smoke must be rerun after the current md rebuild.
  - **Earlier B4a comparison (before owner chose md):** sm recall 52/68 without list, 68/68 with; peak ~150 MiB, load ~0.3s, 100KB scan ~1.5s. md recall 52/68 without, 68/68 with; peak ~354 MiB, load ~0.9s, 100KB scan ~1.7s. Those test names overlapped heavily with the then-small list; separate non-overlap estimate is now reported above.
  - **Packaged sidecar:** built with the bundled, hash-verified name model; the sidecar smoke test uploads a synthetic document, parses and scans it **with outbound sockets blocked** (`AEGIS_BLOCK_OUTBOUND_SOCKETS`), and confirms the person "Asha Verma" is found. Sidecar folder 372.2 MiB before packaging. Packaged-sidecar scan of a name-dense synthetic document: 60 person findings, peak RSS ~230 MiB, launch-to-scan ~5.4 s (includes process start, health, upload, parse and first model load).
  - **Installer (B4c):** NSIS x64 installer ~147 MiB, built from this commit; SHA-256 and exact size are recorded in the B4 report. Isolated installed-app smoke passed: health `ok`, build identity matches the source commit, unauthenticated route `401`, no plaintext dev token, uninstaller completed. Growth over the v1.1 installer (~122.5 MiB) is ~25 MiB, well under the 150 MiB stop-and-ask threshold. Local `scripts/test.ps1` exits 0 (487 backend tests, 88.37% coverage; 60 frontend unit tests; 11 browser E2E; 1 real-backend integration). CI installs the pinned `en_core_web_sm` model from `pyproject.toml`, so the backend job exercises name detection too.
- **A3 clean-PC v1.1 test remains pending** (deferred, not cancelled).
