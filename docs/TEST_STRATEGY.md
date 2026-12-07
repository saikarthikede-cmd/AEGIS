# Test Strategy

## Principles

- Security controls must have tests that fail if the control is removed.
- External responses may be mocked only when the test is explicitly about local logic; mocks never prove a provider integration works.
- Tests use real DPAPI, real migrations and real AES-GCM — no crypto stubs.

## Current suite (Phase 0–1)

Run: `scripts\test.ps1` or `.\.venv\Scripts\python.exe -m pytest`

**219 backend tests passing** (Phase 0–4 baseline), plus **9 frontend unit tests** (`npm run test` in
`frontend/`). Phase 5 adds backend E2E/security tests; current tested total is listed in `IMPLEMENTATION_STATUS.md`. Successful `npm run tauri dev` launch with authenticated webview traffic to the backend is recorded there.

| Layer | File | Covers |
|---|---|---|
| Unit | `unit/test_crypto.py` | AES-GCM roundtrip, tamper, wrong key, AAD mismatch, truncation, HKDF separation |
| Unit | `unit/test_keyring.py` | DPAPI key creation/persistence, no plaintext key on disk, token stability/randomness, corrupt key fails closed |
| Unit | `unit/test_blob_store.py` | put/get/delete, ciphertext not plaintext, tamper detection, cross-workspace copy rejection, path traversal resistance, destroy |
| Unit | `unit/test_logging.py` | API keys, passwords, private keys, connection strings, emails, exception-arg redaction, idempotent logging setup, uvicorn access handled |
| Unit | `unit/test_config.py` | Strict Local default, origin allowlists, dev origins, path derivation, non-loopback bind rejection, file-key fallback default |
| Unit | `unit/test_document_validation.py` | Type detection from bytes, filename sanitisation, size/empty/type-mismatch rejection |
| Unit | `unit/test_text_parser.py` | TXT decoding, line-ending normalisation, line/char provenance, invalid UTF-8 |
| Unit | `unit/test_docx_parser.py` | Paragraph/table order + offsets, arbitrary/corrupt zip rejection, compression-ratio limit |
| Unit | `unit/test_pdf_parser.py` | Multi-page extraction, page offsets, malformed/encrypted rejection, block provenance |
| Unit | `unit/test_chunker.py` | Stable IDs, source-span invariant, heading path, overlap, oversize split, config validation |
| Unit | `unit/test_vector_index.py` | FAISS cosine ranking, serialize/deserialize, dimension/finite/normalization/duplicate-ID rejection |
| Unit | `unit/test_embeddings_context.py` | Context token budget, dedupe, source refs, model-manifest integrity, offline provider |
| Unit | `unit/test_privacy_detectors.py` | Every detector category, Luhn/mod-97 validation, entropy vs prose, offset integrity, clean-text false-positive controls |
| Unit | `unit/test_sanitizer.py` | Redaction irreversibility, stable/reversible tokens, workspace scoping, encrypted map (no raw value), tamper fail-closed, malformed map, 128-bit tokens, concurrent map serialization |
| Unit | `unit/test_policy_engine.py` | Rule matrix R0–R10, default-deny, Strict Local Mode, provider/agent allowlist, approval-hash binding, determinism |
| Unit | `unit/test_provider_gateway.py` | Dormant block-before-transport, adapter exact-bytes via mock transport, allowlist rejection, Ed25519 signature bind/reject, transmit-once |
| Integration | `integration/test_workspaces_api.py` | Health, CRUD, duplicate names, soft-delete reuse, validation, 404 |
| Integration | `integration/test_workspace_service.py` | Service lifecycle, case-insensitive conflicts, update/audit, delete destroys blobs, audit redaction |
| Integration | `integration/test_documents_api.py` | Upload + validation, listing, deletion, workspace scoping, auth |
| Integration | `integration/test_document_parsing.py` | TXT/DOCX/PDF parse flow, encrypted extracted output, pre-parse 409 |
| Integration | `integration/test_document_chunking.py` | Chunk API, dedupe 409/override, chunk index destruction on delete |
| Integration | `integration/test_local_intelligence.py` | Index ciphertext, workspace isolation, stale-index detection, index destruction on delete |
| Integration | `integration/test_intelligence_api.py` | `/intelligence/*` endpoints, model-unavailable, index-required 409, auth |
| Integration | `integration/test_privacy_api.py` | Scan + report flow, no raw-value leakage, encrypted report, corruption fail-closed, workspace scoping, auth |
| Integration | `integration/test_privacy_sanitization.py` | Sanitize endpoint, tokenized/redacted output, encrypted derivative, workspace token map, delete + workspace-delete cleanup |
| Integration | `integration/test_policy_api.py` | Classification default/update, policy info, dry-run evaluate (strict-local deny, approval allow), 404, auth |
| Integration | `integration/test_approval_api.py` | Preview exact/sanitized, Tauri-key registration, signature approve/reject, forged rejection, dormant execute |
| Integration | `integration/test_approval_lifecycle.py` | Approvals revoked + preview payloads destroyed on document/workspace delete |
| Integration | `integration/test_audit_chain.py` | Chain verification, tamper detection at the modified sequence |
| Security | `security/test_api_security.py` | Token required, wrong token, bearer, headers, Host rejection, CORS allow/deny, token not leaked, 413 limit |
| Security | `security/test_workspace_isolation.py` | Per-workspace blob keys, deleted-workspace data destruction |
| Frontend | `src/**/*.test.ts(x)` | `apiRequest` auth header + error envelope mapping, formatters, error boundary recovery |

CI runs both suites on every push and pull request (`.github/workflows/ci.yml`).

## Planned layers

### Phase 1 — Document engine (implemented)
- Parser unit tests for PDF/DOCX/TXT (text, page map, provenance). **Done.**
- Malformed/truncated/encrypted PDFs; arbitrary/corrupt zip; compression-ratio bomb; oversize/empty/wrong type. **Done.**
- OCR fixture set — **out of scope** (no OCR; reported as empty, not fabricated).

### Phase 2 — Intelligence (implemented)
- Chunk boundary and overlap invariants. **Done.**
- Determinism of embeddings given fixed model/version. **Done (model pinned + hash-verified).**
- Retrieval relevance on a labelled Q/A set (recall@k, MRR) — not just "it returns something". **Pending: no labelled corpus yet.**
- Workspace isolation at query level; provenance accuracy. **Done.**

### Phase 3 — Privacy (in progress)
- Labelled corpus with expected spans; measure precision/recall per category. **Detection done** (1.000/1.000 on the small built-in corpus); a large real corpus is pending.
- Redaction irreversibility; token mapping encryption; mapping never in payload. **Done** (secrets redacted irreversibly; email/phone/private-IP tokenized; map encrypted, workspace-scoped; tokens carry no category).
- Secret fixtures (AWS, GitHub, private keys, connection strings), including false-positive controls. **Done.**
- Prompt-injection fixtures treated as data. **Done** (`security/test_prompt_injection.py`).

### Phase 3 — Policy & Strict Local Mode (implemented)
- Policy matrix: every rule allow/deny; default deny; policy-version invalidation. **Done.**
- Per-agent package isolation. **Done (static agent scoping).** Cumulative disclosure-ledger accumulation **pending**.
- Strict Local Mode enforcement + fail-closed behaviour. **Done (R1).**

### Phase 4 — Gateway & orchestration (implemented, dormant)
- Approval hash mutation (one byte) → blocked. **Done (exact-bytes + approval binding).**
- Provider substitution after approval → blocked. **Done (provider bound in approval).**
- Missing/expired approval → blocked. **Done.**
- Policy re-evaluation at send time → mismatch blocks. **Done (gateway re-runs policy).**
- Unauthorized provider → blocked. **Done (allowlist + adapter mismatch).**
- Timeout, 4xx, 5xx, malformed JSON handling. **Done (normalized errors).**
- **Provider adapter and gateway**: an approved, synthetic live request to Groq succeeded (G4), and the credential is read only via Windows Credential Manager. This does not prove sustained reliability, rate-limit behavior under load, or correctness of responses.

## Phase 5 — Integration & release (in progress)
- Backend end-to-end workflow and negative controls; external execution is asserted to fail closed because egress stays disabled.
- Leakage regressions check outbound payloads, encrypted artifacts, and metadata-only privacy reports.
- Prompt-injection fixtures check that retrieved instructions remain untrusted content and response validation flags injection/leak signals.
- PyInstaller onedir sidecar packaging is built and smoke-tested in isolation. Installer-level smoke remains pending.
- Performance measurement and demo script are being completed.
- Playwright was explicitly deferred for this slice; no browser automation dependency is installed.

### End-to-end (backend harness)
Upload → extract → chunk → index → retrieve → scan/sanitize → context → policy dry run → preview → Tauri-signature verification → execute blocked (dormant), plus stale-index/auth/tamper negative cases.

## Semantic checks and reproducible validation

`scripts/validate_foundation.ps1` starts an isolated backend (port 8766, temporary data directory),
then verifies health, unauthenticated rejection, workspace creation/list/fetch, and the audit hash
chain using the application's own verifier. It does not touch `%LOCALAPPDATA%\AEGIS`.

Desktop handshake validation: `npm run tauri dev` builds the shell, launches the window, and the
backend log shows authenticated `GET /api/v1/health` and `GET /api/v1/workspaces` requests from the
webview. The token is fetched through the Tauri `get_api_token` command when `VITE_AEGIS_TOKEN` is
absent.

## CI recommendation

On every change: `pytest`, `ruff check`, `tsc --noEmit`, `vite build`, `cargo check`, dependency audit. Security tests are part of the default run, not a separate opt-in job.

**Implemented:** `.github/workflows/ci.yml` runs backend (ruff + pytest + `pip-audit`), frontend (typecheck + Vitest + production build), and Rust Tauri shell (`cargo check --locked`) jobs on every push and pull request.

## Test data policy

- Fixtures are synthetic; no real customer data or live credentials.
- Any secret-like fixture is clearly fake and generated for detection tests.
- Large-file fixtures are generated at test time, not committed.
