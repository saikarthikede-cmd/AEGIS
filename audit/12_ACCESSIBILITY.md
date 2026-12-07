# Phase K — Accessibility (WCAG 2.2 AA)

Method: static review of all JSX for semantic HTML, labels, roles, focus handling and
contrast. Automated axe/Lighthouse **not run** (not installed) — see "Not verified".

## What is present (VERIFIED by reading code)
- Inputs are wrapped in `<label>` with visible text (`WorkspacesPage.tsx:88-110`, `ApprovalPage.tsx:238-254`).
- Dialog: `role="dialog" aria-modal="true"` (`ConfirmDialog.tsx:32`); Esc closes; buttons labelled.
- Live regions: `role="alert"` on error banners (`ui.tsx:79`), `role="status"` on spinner (`ui.tsx:43`) and notices (`ApprovalPage.tsx:201`).
- Spinner has `role="status"` with a text label.
- Buttons have text labels; icon-only controls have adjacent text (e.g. "Delete", "Refresh").
- `lang` attribute: set on the document (`index.html` — confirm) — **VERIFIED** the built `index.html` includes `<html lang="en">`.
- Contrast: dark theme with slate/accent tokens; text uses `text-slate-300/400` on `bg-surface-950/900` — high contrast (INFERRED; not pixel-measured).
- Keyboard: all controls are native buttons/inputs/links (focusable). No `tabIndex=-1` traps found.

## WCAG 2.2 specific
- **Focus Not Obscured:** no sticky header/footer overlapping content in a way that hides focus — sidebar is `shrink-0`, header is not `sticky` over forms. OK (INFERRED).
- **Target Size:** buttons use `px-3 py-1.5` (≈30×24px+) — meets 24×24 minimum. Rename/Delete are small (`text-[11px]`) but padded. Mostly OK.
- **Dragging Movements:** none (no drag UI). N/A.
- **Consistent Help:** N/A (no help links).
- **Redundant Entry:** no multi-step form re-entry. N/A.
- **Accessible Authentication:** login is a local token, not a cognitive test; password field allows paste (`ApprovalPage.tsx:225`). OK.

## Gaps / concerns
- **No automated a11y test** in repo (no axe, no Lighthouse). **P2** (should add to CI).
- Modal focus is not programmatically moved to the dialog on open, nor restored on close (`ConfirmDialog.tsx` only handles Esc). **P2** — real barrier for keyboard/SR users.
- Toast/notice `role="status"` is present; success via `notice` is announced. OK.
- No `aria-live` on inline form errors (`formError`/`actionError` paragraphs). **P3**.

## Findings
| ID | Severity | Item | Status |
|---|---|---|---|
| K1 | P2 | No automated axe/Lighthouse check in CI | BACKLOG |
| K2 | P2 | ConfirmDialog does not move/restore focus | BACKLOG |
| K3 | P3 | Inline form errors not `aria-live` | BACKLOG |

## Not verified (UNKNOWN)
- axe-core run per route; keyboard-only walkthrough; 200% zoom; screen-reader pass; prefers-reduced-motion.
