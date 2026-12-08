# Recheck (2026-12-08) — Gaps found, issues list, and remediation plan

Trigger: owner re-evaluated with other tools and suspected gaps. Baseline: tag `v0.1.0`
(current `main`, clean tree, 8 commits). This is a fresh adversarial pass on the current
tree, not a repeat of the historical `audit/` packet (which is labelled historical).

Assumptions: Windows 11 x64 desktop prototype; loopback backend; egress off by default.
Production URL/region/users/SLOs/compliance: **UNKNOWN** (no deployment record found).

## 1. Verified environment (commands run)

| Check | Command | Result |
|---|---|---|
| Backend tests | `pytest backend/tests` | **264 passed** |
| Backend coverage | `--cov=backend/app` | **88%** (gate 85) |
| Ruff | `ruff check backend` | clean |
| Frontend lint | `npm run lint` (ESLint) | clean |
| Frontend unit | `npm run test` | **22 passed** |
| Frontend build | `npm run build` | clean |
| Playwright E2E + axe | `npx playwright test` | **6 passed** |
| Migrations | upgrade→base→head | OK (0001…0009 round-trip) |
| pip-audit / npm audit | — | 0 / 0 |
| vulture ≥80 | — | clean |

The tag claims these gates; **I re-ran all of them and they hold.** Credit where due.

## 2. Issues found (with evidence)

### P1 — BLOCKER: document upload rejects common files (UI "Upload" is broken for them)
- Location: `frontend/src/services/documents.ts:68` sends
  `declared_media_type = file.type || "application/octet-stream"`;
  `backend/app/document_engine/validation.py:147` rejects any declared type that differs
  from the byte-sniffed type.
- Evidence (ran against the real API):
  - `.txt` declared `application/octet-stream` → **HTTP 415 type_mismatch**
  - `.csv` declared `text/csv` → **HTTP 415 type_mismatch**
  - `.md` declared `application/octet-stream` → **HTTP 415 type_mismatch**
  - `.txt` with no declared type → 201; `.txt` declared `text/plain` → 201
- Impact: On Windows, browsers frequently report an empty `File.type` (→ client sends
  `application/octet-stream`) or a non-canonical type (`text/csv`, `application/msword`).
  Those uploads fail with a 415 the user cannot fix. The server already sniffs bytes
  authoritatively, so the client's *claim* adds no security and breaks real use.
- Why tests missed it: no test posts a mismatched/empty declared type; the E2E suite mocks
  the API entirely (see P2).

### P2 — No UI→backend integration test (the gap the owner suspected)
- `frontend/e2e/app.spec.ts:45-178` intercepts **every** `/api/v1/**` call with mocks.
  The suite proves the UI renders and is accessible, but nothing exercises the real
  React UI against the real FastAPI backend. P1 is invisible to it.
- Evidence: `grep page.route` → all routes mocked; no test boots the backend.

### P3 — Dead code / drift introduced by the UI commit
- `frontend/src/pages/PlaceholderPage.tsx` — no longer imported anywhere (all routes are
  real pages). Dead file.
- `backend/app/document_engine/validation.py:24,28` — `SUPPORTED_MEDIA_TYPES` and
  `_EXTENSIONS` are unused (grep: only definitions).
- `frontend/e2e/app.spec.ts:47` — sets `localStorage["aegis-test-mode"]` that nothing
  reads (grep: no reader). Dead test setup + misleading comment.
- `frontend/src/services/approvals.ts` and `frontend/src/services/history.ts` both define
  `BrokeredResult` (and `approvals.ts` also `ExecutionResult`) — duplicated response types.
- `ExecutionOut.task_id` was added (`provider_gateway/schemas.py:58`) but the frontend
  `ExecutionResult` type was not updated — minor DTO drift.

### P3 — Documentation drift
- `README.md` says "19 frontend tests"; actual is **22**. `FLOW.md` and the tag say 22.
- README status line says "browser/desktop end-to-end verification has not yet been
  performed" while CI now runs Playwright — reconcile the wording either way.
- Axe test uses `wcag2a/2aa/21a/21aa` tags — WCAG **2.1**, not 2.2 (the directive asked
  for 2.2 AA). Gaps 2.2-specific criteria (target size, focus-not-obscured) are unverified.

### P3 — Phase 6 UI completion caveats (honest, but gaps)
- No live Tauri manual verification recorded for the new pages (README says "manual
  verification pending"). The desktop approval path is only unit/integration tested.
- `task_runs` history is written on execute; because egress is off, only `blocked` rows
  appear in normal use — the Results page is empty by design. Correct, but a demo gap.

## 3. Remediation plan (best-order flow)

1. **Fix P1 (upload)** — root cause is the client supply of an unreliable declared type.
   - Backend: treat empty/`application/octet-stream` as "no claim"; accept canonical
     aliases (`text/csv`, `text/markdown`, `text/x-markdown`, `application/csv` → TXT);
     keep rejecting a genuinely conflicting specific claim.
   - Frontend: stop sending `declared_media_type` (byte sniffing is authoritative).
   - Add backend regression tests for byte-sniffing vs generic/aliased/conflicting claims.
2. **Close the P2 gap** — add a real-backend UI integration test (Playwright spec that
   boots the backend and drives the UI through workspace→upload→parse), so P1-class bugs
   cannot hide. If Playwright+backend wiring is too heavy for CI, add a Vitest-level
   integration test that calls the real API via `fetch` against a spawned server.
3. **Remove P3 dead code** — delete `PlaceholderPage.tsx`, unused validation constants,
   the dead `localStorage` line; consolidate the duplicated result types.
4. **Fix P3 docs** — correct counts and the 2.1-vs-2.2 axe claim.
5. **Ship flow** — branch `fix/final-audit-gaps`, small commits, re-run full suite
   (`scripts/test.ps1`), then tag a patch release.

Items left as accepted/backlog: live Tauri manual pass, WCAG 2.2-specific automated
criteria, and the Results/Tasks demo emptiness (by design while egress is off).

## 4. Resolution status (this pass)

| ID | Issue | Status | Evidence |
|---|---|---|---|
| P1 | Upload 415 for generic/alias declared types | **FIXED** | backend `_normalise_claim` + frontend stops sending declared type; 14 new regression tests; verified 415→201 |
| P2 | No UI→real-backend integration test | **FIXED** | `frontend/e2e-integration/` + `playwright.integration.config.ts`; passes; wired into `scripts/test.ps1` |
| P3 | Dead `PlaceholderPage.tsx` | **FIXED** | deleted; typecheck/lint/build green |
| P3 | Unused `SUPPORTED_MEDIA_TYPES`, `_EXTENSIONS` | **FIXED** | removed; vulture clean |
| P3 | Dead `localStorage` line in E2E | **FIXED** | removed |
| P3 | Duplicated `BrokeredResult`/`ExecutionResult` types; missing `task_id` | **FIXED** | consolidated into `history.ts`; `ExecutionResult.task_id` added |
| P3 | README/FLOW test counts wrong (264/19) | **FIXED** | corrected to 278 / 22 / 6 |
| P3 | axe claimed WCAG 2.1 only | **FIXED** | added `wcag22aa`; passes on 11 routes |
| — | Live Tauri manual pass; Results/Tasks demo emptiness | BACKLOG | by design / needs a desktop session |

Post-fix totals: **278 backend tests, 22 frontend unit, 6 mocked E2E, 1 real-backend
integration E2E**; ruff/ESLint/typecheck/build/cargo/audits clean; migrations 0001–0009
round-trip; egress still off by default.
