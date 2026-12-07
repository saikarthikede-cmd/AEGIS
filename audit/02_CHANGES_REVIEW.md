# Phase B — New Changes Audit (diff vs baseline)

Baseline: commit `c1d834d` ("Harden startup…") — the only prior commit reachable from
`main`; no release tags exist (`git tag` empty). Branch: `main`. **All Phase 2–5 work is
uncommitted.**

Commands run (VERIFIED):
- `git rev-parse --abbrev-ref HEAD` → `main`
- `git tag` → (empty)
- `git log --oneline` → `c1d834d`, `e853252`
- `git diff --stat c1d834d -- .` → `53 files changed, 3367 insertions(+), 393 deletions(-)`
- `git status --porcelain` → **128 entries** (75 untracked paths incl. directories, 53 modified tracked files)

## B1. Change set

The change set is the entire Phase 1–5 body of work (untracked + modified). It is not a
small diff to review; it is the product. Reviewed by reading every file (see
`03_SYSTEM_MAP.md` for the inventory and coverage statement).

Rename/delete check: `git status` shows modifications and untracked additions; no
unexpected deletions. `core/keyring.py` path changed earlier (`encrypted_storage/keyring.py`)
— confirmed present, not lost.

## B2. Per-file review (representative; every file was read in Phase C/D)

| File | Change summary | Risk | Findings | Verdict |
|---|---|---|---|---|
| `backend/app/config.py` | Add `external_egress_enabled`, `groq_model`, `groq_reasoning_effort`; loopback validator | HIGH | Defaults fail closed; validator tested (`test_config.py`) | OK |
| `backend/app/main.py` | Add 6 routers + middleware | HIGH | Host/CORS/size/headers correct; CSP is API-only | OK |
| `backend/app/core/database.py` | `BEGIN IMMEDIATE` + `isolation_level=None` | HIGH | Concurrency fix; documented tradeoff (serialized writers) | OK |
| `backend/app/encrypted_storage/blob_store.py` | Add `_SAFE_WORKSPACE_ID` allowlist | HIGH | Closes CWE-22 traversal; tested | OK |
| `backend/app/privacy_engine/detectors.py` | Rewrite private-key detection as linear scan; bound email/phone | HIGH | Removes ReDoS; `_find_private_keys` is linear | OK |
| `backend/app/local_intelligence/embeddings.py` | Add process-wide `get_cached_embedder` | MEDIUM | Lock-guarded cache; avoids per-request model rebuild | OK |
| `backend/app/api/routes/intelligence.py` | Resolve workspace before blob path; use cached embedder | HIGH | Fixes traversal reachability + perf | OK |
| `backend/app/provider_gateway/*` | New gateway/approval/execution/broker | HIGH | Exact-bytes binding; single-use; fail-closed | OK |
| `backend/app/api/routes/providers.py` | Credential write-only API | HIGH | Uses `SecretStr`; never echoes | OK |
| `backend/app/orchestrator/orchestrator.py` | New orchestrator entry point | MEDIUM | **Unused** (see Phase D) | ASK |
| `frontend/src-tauri/src/lib.rs` | Sidecar spawn + readiness probe + token IPC | HIGH | Release path only; token in memory | OK |
| `frontend/src/pages/*` | Real Dashboard/Workspaces/Settings/Approval pages | LOW | Copy was stale; fixed | FIXED |
| `frontend/src/app/HealthContext.tsx` | Poll health every 30s | LOW | Cleanup on unmount present | OK |
| `.github/workflows/ci.yml` | 3 jobs, coverage gate | MEDIUM | Uses `--cov-fail-under=85` | OK |
| `packaging/*`, `scripts/*` | Sidecar + installer + smokes | HIGH | Verified by run (Phase N) | OK |

## B3. Change-risk classification

- **HIGH:** `config.py`, `main.py`, `core/database.py`, `encrypted_storage/*`,
  `privacy_engine/*`, `provider_gateway/*`, `api/routes/*`, `src-tauri/*`, `packaging/*`,
  `scripts/*`, CI. Each has dedicated tests or a runnable smoke; rollback = revert file.
- **MEDIUM:** `local_intelligence/*`, `document_engine/*`, frontend services/hooks.
- **LOW:** pages copy/styling.

## B4. Leftovers introduced by the changes (VERIFIED via grep)

- Debug output: **none** in app code. (`console.error` in `ErrorBoundary.tsx:26` is intentional local-only error logging.)
- TODO/FIXME/HACK/TEMP/"remove before merge": **none** in app code.
- Commented-out code blocks: **none** (ruff ERA001 clean).
- Hardcoded URLs: only loopback allowlists (`config.py:33-34`) and `api.ts:6` default base — intentional, not staging leakage.
- `.only` / `.skip` in tests: **none** (grep clean).
- Disabled lint rules: a few inline `# noqa: BLE001` with justification comments (health/parse normalization) — acceptable.
- Lockfiles: `package-lock.json`, `Cargo.lock`, `requirements.lock` all updated deliberately alongside dependency changes.
- **Stale copy (introduced/left by the change):** Dashboard/Settings claimed backend features were "Not yet implemented"/"arrives in Phase 6" — factually wrong after Phase 4. **FIXED** in this audit.

## B4b. Uncommitted state (blocks release hygiene)

- 128 uncommitted entries on `main`. Nothing here is committed, so "what changed" cannot
  be reviewed as a PR diff and cannot be cleanly rolled back. **This is a release-process
  blocker** (see Verdict): the release must be committed (or moved to a `release/final-audit`
  branch) before deploy.
