# Test Strategy

## Principles

- Security controls must have tests that fail if the control is removed.
- External responses may be mocked only when the test is explicitly about local logic; mocks never prove a provider integration works.
- Tests use real DPAPI, real migrations and real AES-GCM — no crypto stubs.

## Current suite (Phase 1)

Run: `scripts\test.ps1` or `.\.venv\Scripts\python.exe -m pytest`

**58 tests passing** (as of the foundation build). Successful `npm run tauri dev` launch with
authenticated webview traffic to the backend is recorded in `IMPLEMENTATION_STATUS.md`.

| Layer | File | Covers |
|---|---|---|
| Unit | `unit/test_crypto.py` | AES-GCM roundtrip, tamper, wrong key, AAD mismatch, truncation, HKDF separation |
| Unit | `unit/test_keyring.py` | DPAPI key creation/persistence, no plaintext key on disk, token stability/randomness, corrupt key fails closed |
| Unit | `unit/test_blob_store.py` | put/get/delete, ciphertext not plaintext, tamper detection, cross-workspace copy rejection, path traversal resistance, destroy |
| Unit | `unit/test_logging.py` | API keys, passwords, private keys, connection strings, emails, exception-arg redaction, idempotent logging setup, uvicorn access handled |
| Unit | `unit/test_config.py` | Strict Local default, origin allowlists, dev origins, path derivation, non-loopback bind rejection |
| Integration | `integration/test_workspaces_api.py` | Health, CRUD, duplicate names, soft-delete reuse, validation, 404 |
| Integration | `integration/test_workspace_service.py` | Service lifecycle, case-insensitive conflicts, update/audit, delete destroys blobs, audit redaction |
| Integration | `integration/test_audit_chain.py` | Chain verification, tamper detection at the modified sequence |
| Security | `security/test_api_security.py` | Token required, wrong token, bearer, headers, Host rejection, CORS allow/deny, token not leaked, 413 limit |
| Security | `security/test_workspace_isolation.py` | Per-workspace blob keys, deleted-workspace data destruction |

## Planned layers

### Phase 2 — Document engine
- Parser unit tests for PDF/DOCX/TXT (text, page map, metadata, hash).
- Malformed/truncated/encrypted PDFs; zip bombs; oversized files; wrong MIME.
- OCR fixture set (optional P1).

### Phase 3 — Intelligence
- Chunk boundary and overlap invariants.
- Determinism of embeddings given fixed model/version.
- Retrieval relevance on a labelled Q/A set (recall@k, MRR) — not just "it returns something".
- Workspace isolation at query level; provenance accuracy.

### Phase 4 — Privacy
- Labelled corpus with expected spans; measure precision/recall per category.
- Redaction irreversibility; token mapping encryption; mapping never in payload.
- Secret fixtures (AWS, GitHub, private keys, connection strings), including false-positive controls.
- Prompt-injection fixtures treated as data.

### Phase 5 — Context & policy
- Per-agent package isolation.
- Disclosure ledger accumulation and cross-request linkage.
- Policy matrix: every rule allow/deny; default deny; policy-version invalidation.
- Repeated-disclosure scenario.

### Phase 6 — Gateway
- Approval hash mutation (one byte) → blocked.
- Provider substitution after approval → blocked.
- Missing/expired approval → blocked.
- Policy re-evaluation at send time → mismatch blocks.
- Unauthorized provider → blocked.
- Timeout, 4xx, 5xx, malformed JSON handling.
- A real provider smoke test, clearly separated from mocked tests.

### Phase 7 — Orchestration
- Agent A cannot read Agent B's package.
- Partial failure and timeout handling.
- Conflicting findings surfaced, not resolved silently.
- Validation distinguishes verified/suggested/unsupported.

### End-to-end (Playwright + backend)
Upload → extract → retrieve → sanitize → scope → policy → preview → approve → send → validate → results, plus every negative case.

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

## Test data policy

- Fixtures are synthetic; no real customer data or live credentials.
- Any secret-like fixture is clearly fake and generated for detection tests.
- Large-file fixtures are generated at test time, not committed.
