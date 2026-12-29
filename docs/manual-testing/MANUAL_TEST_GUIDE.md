# AEGIS — Manual Test Guide

This guide describes the implemented v1.2 screens (the one-screen **Ask** flow plus the
other routes). The manual desktop walkthrough remains pending; automated API/unit/build
checks do not substitute for a human walkthrough. The synthetic fixture
`docs/manual-testing/test1.txt` is used. **Everything here is local and synthetic.
External transmission stays disabled.**

## Current manual-verification status

- Automated backend tests: 596 passing in the latest recorded run (2026-12-29).
- Automated frontend tests: 80 passing; ESLint, typecheck and production build pass.
- Playwright browser E2E: 12 tests pass, including axe WCAG 2.1/2.2 A/AA on all 12 routes,
  plus 4 real-backend integration tests.
- Manual desktop UI walkthrough: pending.
- External egress: disabled by default. Do not enable it as part of this guide.

---

## 0. One-time setup

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
```

This creates the Python venv, installs backend and frontend dependencies, and generates icons.
Provisioning the optional embedding model is a separate, explicit network download and is
not required for browsing the app:

```powershell
.\.venv\Scripts\aegis-provision-embedding-model.exe --download
```

## 1. Synthetic test document

`docs/manual-testing/test1.txt` contains fictional markers for email, phone, private IP,
AWS-like key, password assignment and private-key detection. They are not real credentials.
Do not replace the fixture with production content or real credentials during testing.

## 2. Start the application

```powershell
powershell -ExecutionPolicy Bypass -File scripts\dev.ps1
```

This starts the local backend, Vite and the Tauri desktop window. Development mode writes a
plaintext dev token under `%LOCALAPPDATA%\AEGIS\secrets`; this is dev-only and must not be
used as a production secret-storage pattern.

## 3. Manual UI walkthrough (pending)

Verify the implemented screens using only the synthetic workspace/document:

1. **Ask** (first item): add a document (parse + index automatically), ask a question,
   choose "Stay on this computer" or "Allow AI review of this content" (with confirmation),
   review the masked payload, hide one more item, unmask one non-secret item, approve, send,
   and read the restored answer.
2. Dashboard health and workspace summary.
3. Create a workspace; rename and delete it.
4. Upload `test1.txt`, parse it, inspect extracted text/chunks, then delete it.
5. Run local privacy scan and sanitization; confirm only metadata findings are displayed
   and sanitized output does not contain the raw synthetic markers.
6. If the embedding model is provisioned, build the local index, search, and assemble
   context. Without it, confirm the UI reports unavailable and does not download implicitly.
7. Inspect Agent Manager; confirm it is descriptive only.
8. In Approval Center, prepare/review a local preview. With egress off, confirm Send is
   unavailable or the endpoint fails closed; do not enable egress or add real credentials.
9. Confirm Task Monitor only displays actual execution attempts (none is expected unless
   an approved execution was attempted); it is not a live scheduler.
10. Confirm Results is empty unless a real approved provider request had previously been
    made; do not generate a live request for this walkthrough.
11. Review metadata-only Audit Center events and chain verification.
12. Check Settings and confirm security notes reflect current behavior.

Record browser/desktop issues, keyboard navigation, focus behavior and screenshots without
including real user data. This guide is not evidence that these manual checks have passed.

## 4. Automated checks

```powershell
powershell -ExecutionPolicy Bypass -File scripts\test.ps1
```

Expected latest verified counts: **597 backend tests**, **80 frontend tests** (2026-12-30 at `2e5c0c6`). The script
also checks coverage, Ruff, TypeScript, frontend build, Rust and dependency audits. A
Starlette/httpx deprecation warning may appear and is not a failure.

## 5. Security boundaries

- Do not set `AEGIS_EXTERNAL_EGRESS_ENABLED=true` for this manual walkthrough.
- Do not add a real provider key or run `scripts/smoke_live_provider.py`.
- Do not upload real documents or credentials; use the synthetic fixture only.
- Browsing UI screens must not initiate provider requests.
