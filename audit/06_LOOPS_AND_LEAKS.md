# Phase E — Loops, Runaway Processes and Resource Leaks

Method: targeted code review of every loop/retry/timeout/subscription in the app, plus
runtime reasoning. No `while(true)`/`for(;;)`/recursion-on-user-data exists.

## E1. Code-level loops
- **No `while(true)` / `for(;;)` / `loop {}`** in app code. The only `while` loops are:
  - `frontend/src-tauri/src/lib.rs:224` — release readiness probe, bounded by `Instant::now() + 20s` and `child.try_wait()`. **OK (bounded).**
  - `provider_gateway/` — none.
  - `chunker._split_sentences/_hard_split` — `finditer`/`range` over bounded input; size cap enforced upstream. **OK.**
- **Recursion:** none. `chunker` uses iteration; `docx`/`pdf` parse with library generators bounded by page/entry limits.
- **Retry logic:** none on the provider path. `openai_compatible.complete` performs exactly one POST with a 60s timeout (`DEFAULT_TIMEOUT_SECONDS`). **No retry storm.** (A provider failure surfaces as `provider_request_failed` and the approval stays consumed — a fresh approval is required.)
- **Polling:** frontend `HealthContext` polls `/health` every 30s; the interval is cleared on unmount (`HealthContext.tsx:37`). **OK (bounded, cleaned up).**
- **Reconnect loops:** none (no websockets/SSE).
- **Event re-emit:** none.

## E2. Frontend render/state loops
- `HealthContext.refresh` is a `useCallback([])`; `useEffect([refresh])` — stable identity, no loop. **OK.**
- `useWorkspaces.load` is `useCallback([])`; `useEffect([load])` — stable. **OK.**
- No `setState` during render; no inline object dependencies passed to effects that write the same state.
- `ConfirmDialog` registers/removes a `keydown` listener keyed on `[open, onCancel]`; `onCancel` is a stable `setState` call from the parent arrow (re-created on render but the effect cleanly removes). **Minor:** `onCancel` identity changes each render → listener re-binds; harmless, not a leak.
- No intervals/timeouts/subscriptions left uncleaned. `api.ts` clears its timeout in `finally`.

## E3. Navigation/auth loops
- HashRouter; no route guards, no login redirect chain. **OK.**
- Token refresh: single `getApiToken` with a bounded retry (120 attempts × 250ms = 30s) then throws. No 401→refresh→401 loop (there is no refresh endpoint). **OK.**

## E4. Backend/system loops
- No webhooks, triggers, queues, schedulers, or cron. **OK.**
- Circular imports: not tool-verified (madge unavailable), but manual review of `app/*` shows acyclic layering (`api → service → storage`); `provider_gateway` imports `policy_engine`/`privacy_engine`, never the reverse. **OK (INFERRED).**
- **In-memory growth:**
  - `embeddings._EMBEDDER_CACHE` — grows by `(cache_dir, model_name)`; effectively bounded to ≤1 in practice. **OK.**
  - `tokenmap._WORKSPACE_LOCKS` — grows one `RLock` per workspace, never evicted. Bounded by number of workspaces; **accepted** for a single-user desktop app (documented). **P3.**
  - No global arrays/maps that grow per request.
- **Unbounded queries:** list endpoints are workspace-scoped; `list_workspaces`/`list_documents` have no explicit `LIMIT`, but the data is single-user local and user-created. **P3 (no pagination)** — noted, not a launch blocker for a desktop prototype.

## E5. AI/agent loops
- No agent tool-calling loop, no model-output re-feed, no multi-step orchestration (single request/response). **N/A.**
- Provider retries: none (single bounded call). Cost cap: bounded by `max_completion_tokens` (default 4096) and `reasoning_effort=low`. **OK.**

## E6. Runtime proof
- Full test suite runs in ~19s with no hang. Sidecar smoke and installed-app smoke both
  start and stop cleanly (verified in Phase N).
- Not performed: 15–30 min soak on the packaged app (**UNKNOWN** — no long-running soak
  harness in repo). Recorded in the verdict.

## Findings
| ID | Severity | Item | Action |
|---|---|---|---|
| E-A | P3 | `tokenmap._WORKSPACE_LOCKS` unbounded (one lock/workspace) | BACKLOG |
| E-B | P3 | List endpoints have no pagination | BACKLOG |
| E-C | P3 | `ConfirmDialog` re-binds keydown listener each render | BACKLOG |
| — | — | No P0/P1/P2 loop or leak found | — |
