# Test Strategy

## Principles

- Security controls must have tests that fail if the control is removed.
- External responses may be mocked only when the test is explicitly about local logic; mocks never prove a provider integration works.
- Tests use real DPAPI, real migrations and real AES-GCM — no crypto stubs.

## Current suite (v1.2)

Run: `scripts\test.ps1` or `.\.venv\Scripts\python.exe -m pytest`

**597 backend tests passing** (v1.2, 2026-12-30 at `2e5c0c6`), plus **80 frontend unit tests** (`npm run test` in
`frontend/`), **12 mocked Playwright browser tests** and **4 real-backend integration
tests**. Exact counts are recorded in `IMPLEMENTATION_STATUS.md` after each run.

| Layer | File | Covers |
|---|---|---|
| Unit | `unit/test_crypto.py` | AES-GCM roundtrip, tamper, wrong key, AAD mismatch, truncation, HKDF separation |
| Unit | `unit/test_keyring.py` | DPAPI key creation/persistence, no plaintext key on disk, token stability/randomness, corrupt key fails closed |
| Unit | `unit/test_blob_store.py` | put/get/delete, ciphertext not plaintext, tamper detection, cross-workspace copy rejection, path traversal resistance, destroy |
| Unit | `unit/test_logging.py` | API keys, passwords, private keys, connection strings, emails, exception-arg redaction, idempotent logging setup, uvicorn access handled |
| Unit | `unit/test_config.py` | Strict Local default, origin allowlists, dev origins, path derivation, non-loopback bind rejection, test-only mocks refused in production |
| Unit | `unit/test_detection_formats.py` | v1.2 config/code/markup/CLI/header/SQL credential formats, match and near-miss |
| Unit | `unit/test_data_integrity.py` | Bundled data-file SHA-256 verification; missing/empty/changed file refused |
| Unit | `unit/test_names.py` | Offline name detection, initials rule, second-signal list, offline, fail-closed, status |
| Unit | `unit/test_indian_name_lexicon.py` | Lexicon size, source note, stoplist filtering, real-name preservation |
| Unit | `unit/test_preview_review.py` | Review items from merged masks, per-body offsets, unmask-all |
| Unit | `unit/test_privacy_detectors.py` | Every detector category, Luhn/mod-97/Verhoeff/GSTIN validation, entropy vs prose, offset integrity, clean-text false-positive controls |
| Unit | `unit/test_sanitizer.py` | Redaction irreversibility, stable/reversible tokens, workspace scoping, encrypted map (no raw value), tamper fail-closed, malformed map, 128-bit tokens, concurrent map serialization |
| Unit | `unit/test_policy_engine.py` | Rule matrix, default-deny, Strict Local Mode, provider/agent allowlist, approval-hash binding, determinism |
| Unit | `unit/test_provider_gateway.py` | Dormant block-before-transport, adapter exact-bytes via mock transport, allowlist rejection, Ed25519 signature bind/reject, transmit-once |
| Integration | `integration/test_privacy_api.py` | Scan + report flow, no raw-value leakage, encrypted report, corruption fail-closed, name-detection status, auth |
| Integration | `integration/test_approval_api.py` | Preview exact/sanitized, review items, extra masks, unmatched masks, unmask, Tauri-key registration, signature approve/reject, dormant execute |
| Integration | `integration/test_task_history_api.py` | Result restore limited to payload tokens, altered/unknown tokens stay, unsupported stays masked, auth |
| Integration | `integration/test_v11_regression.py` | v1.1 behaviours still hold: egress off, signed challenge, single-use approval, prefix-only key recognition, refusals, chain, data reopen |
| Integration | `integration/test_name_detection_failclosed.py` | Fail-closed when the model is missing; reveal is workspace-scoped, token-only, never a secret, no value logged |
| Integration | `integration/test_audit_chain.py` | Chain verification, tamper detection at the modified sequence |
| Security | `security/test_no_raw_values.py` | Full flow leaves no raw planted value (incl. v1.2 names/company/hidden/revealed/restored) in logs/SQLite/blobs/audit |
| Security | `security/test_prompt_injection.py` | Injected instructions stay data; response validation flags only secrets |
| Security | `security/test_api_security.py` | Token required, wrong token, bearer, headers, Host rejection, CORS allow/deny, token not leaked, 413 limit |
| Security | `security/test_workspace_isolation.py` | Per-workspace blob keys, deleted-workspace data destruction |
| Frontend | `src/**/*.test.ts(x)` | `apiRequest` auth header + error envelope mapping, formatters, Ask/Approval review behaviour, shared review hook, error boundary recovery |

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
- Per-agent package isolation. **Done (static agent scoping).** Cumulative disclosure-ledger accumulation **done (R11)**.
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
- Playwright browser tests (12 mocked + 4 real-backend integration) and axe WCAG 2.1/2.2
  A/AA scans pass on all 12 routes.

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
