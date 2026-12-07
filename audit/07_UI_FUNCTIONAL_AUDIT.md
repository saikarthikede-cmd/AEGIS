# Phase F — UI Functional Audit (every button, link, form)

## F1. Interactive-element inventory

Built from static JSX review of all pages (no Playwright crawler exists — see "Not
verified"). Every element statically found is reachable via nav or an in-page control.

| Route | Role | Element | File:line | Handler → endpoint | Result | Issues | Action |
|---|---|---|---|---|---|---|---|
| / | any | Refresh | `DashboardPage.tsx:36` | `refresh()` → GET /health | works | — | — |
| / | any | Manage workspaces / Create workspace | `DashboardPage.tsx:139,153` | Link → /workspaces | works | — | — |
| /workspaces | any | New workspace | `WorkspacesPage.tsx:70` | toggles form | works | — | — |
| /workspaces | any | Create workspace | `WorkspacesPage.tsx:122` | `handleCreate` → POST /workspaces | works | disabled when name blank | — |
| /workspaces | any | Cancel | `WorkspacesPage.tsx:115` | closes form | works | — | — |
| /workspaces | any | name → inline rename | `WorkspacesPage.tsx:169` | opens input | works | — | — |
| /workspaces | any | Save rename | `WorkspacesPage.tsx:161` | `handleRename` → PATCH | works | — | — |
| /workspaces | any | Delete | `WorkspacesPage.tsx:193` | opens ConfirmDialog | works | — | — |
| /workspaces | any | Confirm delete | `ConfirmDialog.tsx:43` | `handleDelete` → DELETE | works | destructive w/ confirmation | — |
| /workspaces | any | dialog Cancel / Esc | `ConfirmDialog.tsx:37` | closes | works | — | — |
| /approvals | any | Refresh | `ApprovalPage.tsx:196` | `reload()` | works | — | — |
| /approvals | any | Store securely | `ApprovalPage.tsx:226` | PUT /providers/groq/credential | works | disabled until input | — |
| /approvals | any | Remove credential | `ApprovalPage.tsx:219` | DELETE credential | works | — | — |
| /approvals | any | Build sanitized preview | `ApprovalPage.tsx:257` | POST /approvals/preview | works | disabled until inputs valid | — |
| /approvals | any | Approve this exact payload | `ApprovalPage.tsx:283` | Tauri `sign_disclosure_approval` → POST approve | works (Tauri only) | — | — |
| /approvals | any | Reject | `ApprovalPage.tsx:284` | POST reject | works | — | — |
| /approvals | any | Send approved request | `ApprovalPage.tsx:285` | POST execute | **disabled while egress off** (by config) | — | — |
| /settings | any | (read-only) | `SettingsPage.tsx` | none | n/a | — | — |
| global | any | nav links | `AppLayout.tsx:34` | router | works | — | — |
| global | any | Backend Retry | `ui.tsx:88` | `onRetry` | works when provided | — | — |
| placeholder routes | any | (no controls) | `PlaceholderPage.tsx` | none | honest "Not implemented" | — | — |

## F2. Checklist results

| Check | Result |
|---|---|
| Real handler | All handlers call real API endpoints or Tauri IPC. No empty/`console.log`/`alert` handlers. |
| Does the real thing | Yes — endpoints exist and are tested. |
| Link destination exists | All `Link`/`NavLink` targets resolve to defined routes. |
| Feedback | Loading (`Spinner`, `busy`), success (`notice`), and error (`ErrorBanner`) states present. |
| Error handling | API failures set an error banner; `busy` reset in `finally` (no stuck spinner). |
| Double-submit safe | Buttons are `disabled={busy}` during requests — prevents duplicate submits. |
| Disabled/hidden states | Correct (e.g. Send disabled unless `egress_enabled && approved`). |
| Permissions | Single-user; no role gating needed. All routes token-gated server-side. |
| Keyboard/screen-reader | Labels present; dialog has `role="dialog" aria-modal`; `role="alert"`/`role="status"` used. **No automated axe run** (see K). |
| Mobile | Desktop app (min window 1100×720). N/A. |
| Destructive actions | Delete workspace uses a confirm dialog; copy states irreversibility. |
| Copy | **FIXED:** header/dashboard/settings copy claimed backend features were unimplemented. |

## F4. Feature end-to-end trace (DONE items)
- Workspace: UI → `useWorkspaces.create` → POST /workspaces → `workspace/service.create_workspace` → SQLite + blob dir + audit → 201 → list update. **Complete.**
- Preview/approve: UI → POST /approvals/preview → retrieve+sanitize+policy → encrypted preview + pending approval → Tauri sign → POST approve → verify → `approved`. **Complete.**
- Execute: POST execute → `execute_approved_preview` → policy recheck + approval + credential → (egress off) 503 → UI error banner. **Complete (fail-closed).**

## F5. Page states
- Dashboard: loading/empty/error/populated handled.
- Workspaces: loading/empty/error/populated handled; form validation present.
- Approval: loading/error/empty(no workspaces)/populated handled.
- Placeholders: static, honest.
- **Not handled:** very-large-data pagination (single-user local; P3).

## F6. Unusable features
None that do nothing. The only "inert" control is **Send approved request**, which is
intentionally disabled while egress is off — and the UI says so explicitly.

## Not verified (UNKNOWN)
- Dynamic crawler over every role/modal (no Playwright; deferred by owner decision).
- Keyboard-only walkthrough and screen-reader test (see Phase K).
