# Phase M — Tests: Complete, Meaningful, Green

## Full suite (VERIFIED, run in this audit)
```
python -m pytest backend/tests
-> 255 passed, 1 warning in ~16-19s
```
- 38 test files; per-file counts verified (see `04_STATIC_ANALYSIS.md`).
- Coverage: `pytest --cov=backend/app` → **88% total** (3471 statements, 428 missed).
- Frontend: `npm run test` → **12 passed** (4 files). `npm run build` clean.

## Skips / only
- `.only`/`.skip`/`@pytest.mark.skip`/`xit`: **none** (grep clean).
- 1 warning: Starlette `TestClient` httpx deprecation — harmless.

## Flakiness
- Full suite run twice in this audit: both **255 passed** (stable). The concurrency test
  (`test_concurrent_appends_preserve_a_single_hash_chain`) exercises the audit-chain fix.

## Coverage of critical modules (from the 88% run)
- `policy_engine/engine.py` 100%; `audit_engine/service.py` 100%; `approval_signatures.py` 100%; `workspace/service.py` 96%; `document_engine/chunker.py` 97%; `privacy_engine/detectors.py` 95%; `blob_store.py` 96%.
- Lower (acceptable): `credentials.py` 49% (DPAPI thin wrapper; Windows-only paths), `model_provisioning.py` 44% (network download), `result_broker.py` 52% (exercised via e2e path), `keyring.py` 67%.
- CI gate: `--cov-fail-under=85` — **passes at 88%**.

## Test quality spot-check (do the tests assert real behavior?)
- `test_gateway_transmits_once_only_with_all_controls` asserts the adapter is called exactly once and blocked on replay — would fail if consume-once broke. ✅
- `test_forged_approval_signature_is_rejected` asserts 403 + approval stays `pending`. ✅
- `test_cross_workspace_copy_cannot_be_decrypted` (blob) asserts AAD/key isolation. ✅
- `test_preview_payload_has_no_raw_sensitive_values` asserts raw values + filename absent from outbound bytes. ✅
- `test_execute_fails_closed_when_egress_disabled` asserts 503 + `egress_blocked`. ✅
These are meaningful; mutation-style failure is demonstrated by the audit's own D5–D8 fixes (regression tests were added and pass).

## Adversarial/failure suite
- `security/test_adversarial_suite.py` (8): fail-closed egress, cross-workspace IDOR, encoded traversal, oversized body, deep JSON, malformed signature, unicode, missing token. ✅
- `security/test_egress_leakage.py` (5), `test_prompt_injection.py` (4), `test_packaged_token.py` (2).

## E2E
- `integration/test_e2e_workflow.py` (2) covers the full happy path + negative controls (stale index, auth, tamper). ✅
- **No browser/UI E2E** (Playwright deferred). UI is covered only by static review + 12 unit tests. **P2** for a release that ships a UI.

## Findings
| ID | Severity | Item | Status |
|---|---|---|---|
| M1 | P2 | No UI/E2E automation; UI verified by review + unit tests only | BACKLOG (owner deferred Playwright) |
| M2 | P3 | No mutation testing / labelled retrieval benchmark | BACKLOG |
- Backend test suite is strong and green. No P0/P1.
