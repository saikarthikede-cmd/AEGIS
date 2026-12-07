# Phase G — Correctness, Error Handling and Edge Cases

## Error swallowing
- No empty `except: pass` in app code. `blob_store.py` uses `contextlib.suppress(OSError)` around best-effort overwrite — intentional, commented.
- `tokenmap._load` catches only the *absence* signal (`BlobNotFoundError`); decryption/parse errors raise and fail closed. **OK.**
- Frontend: every `try/catch` sets user-visible state; no swallowed promise rejections (`.catch` present in `HealthContext`; `void reload()` used deliberately). **OK.**
- Unhandled exceptions: `register_exception_handlers` installs a catch-all `Exception` handler returning a generic 500 (no stack/paths). **OK.**

## Fail-closed
- Egress: `settings.external_egress_enabled=False` → `authorize` raises before credential/network. Verified by `test_e2e_workflow` and `test_provider_gateway::test_gateway_dormant_blocks_before_credential_or_transport`.
- Keyring corruption → raises at startup (`test_keyring`). **OK.**
- Approval invalid/expired/consumed → `EgressBlockedError`. **OK.**

## Timeouts
- Provider HTTP: `DEFAULT_TIMEOUT_SECONDS=60.0` (`openai_compatible.py:20`). **OK.**
- Frontend fetch: 15s default + AbortController (`api.ts:36`). **OK.**
- SQLite busy_timeout=10000ms. **OK.**

## User-facing errors
- Generic bodies via `_error_body`; no SQL/paths/stack. **OK.**

## Input edge cases
- Empty/oversized/type-mismatch uploads rejected (`validation.py`; `test_document_validation.py`). **OK.**
- Deeply-nested JSON body → 422 (`test_adversarial_suite::test_deeply_nested_json_is_rejected`). **OK.**
- Unicode/homoglyph/RTL/NUL in workspace name → handled as inert (`test_unicode_input_is_inert`). **OK.**
- Very long strings: `maxLength` on inputs + Pydantic `max_length` server-side (name 120, description 2000, query 8000, task 120). **OK.**
- Timezones/DST/leap: datetimes stored UTC (`DateTime(timezone=True)`); approval expiry compares tz-aware UTC (`approval_service._utc`). **OK.**
- Numbers: `max_upload_mb` bounded 1–1024; port 1–65535; no money handling. **OK.**

## Idempotency / concurrency
- Approval consume is atomic (`UPDATE … WHERE approved AND consumed_at IS NULL`) before I/O → at-most-once. **OK.**
- Audit chain: `BEGIN IMMEDIATE` serializes app-managed writers; concurrent-append test present (`test_audit_chain.py`). **OK.**
- Duplicate document hash → 409 unless `allow_duplicate`. **OK.**
- Double-submit UI guarded by `busy`. **OK.**

## Transactions
- Services commit per operation; failures roll back the session (SQLAlchemy), and gateway explicitly `rollback()` before recording a failure event. No half-written state found in review. **OK.**

## Findings
None at P0/P1/P2. All checks pass. Residual: single-user concurrency model is accepted
(no multi-user races by design).
