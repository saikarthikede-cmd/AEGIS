# Phase Q — Final Regression Loop

Run after all audit fixes (dead-code removals + stale-copy fixes).

| Step | Command | Result |
|---|---|---|
| Backend suite | `python -m pytest backend/tests` | **255 passed**, 1 warning (~16–20 s) |
| Coverage | `pytest --cov=backend/app` | **88%** (gate 85%) |
| Lint | `ruff check backend` | **All checks passed** |
| Dead-code tools | `vulture backend/app --min-confidence 80` | **no findings** |
| Frontend typecheck | `npm run typecheck` | clean |
| Frontend tests | `npm run test` | **12 passed** |
| Frontend build | `npm run build` | built (302.94 kB js / 94.71 kB gz) |
| Rust shell | `cargo check --locked` | clean |
| Python vuln | `pip_audit` | no known vulnerabilities |
| npm vuln | `npm audit --omit=dev` | 0 vulnerabilities |
| Migrations | upgrade→base→head | OK |
| Sidecar smoke | `scripts/smoke_sidecar.ps1` | PASSED (prior phase) |
| Installer smoke | `scripts/smoke_installer.ps1` | PASSED (prior phase) |

## Re-diff vs baseline
`git diff --stat c1d834d` = 53 tracked files changed + 75 untracked paths. Every change
is either an intended feature (Phases 1–5) or a fix/removal from this audit. No
unexplained change. **Nothing is committed** — the release must be committed/tagged
before deploy (see verdict).

## Manual top-journey walkthrough
- Workspace create/rename/delete: verified in `test_workspaces_api.py`/`test_workspace_service.py` and by UI review.
- Preview→approve→execute(fail-closed): `test_e2e_workflow.py` + `test_approval_api.py`.
- Installed desktop launch: `smoke_installer.ps1` (health ok, 401, uninstall ok).

## Self-verification checklist
- [x] Ran every command reported; outputs are real (pasted above and in phase files).
- [x] Every finding cites file:line or command output.
- [x] Re-verified every file/function name exists before reporting.
- [ ] Every phase checked: A–Q done; **partial** for C (no ESLint/knip/madge/jscpd/axe/Lighthouse — not installed), E (no 30-min soak), J (no load test/CWV), K (no axe), H (no gitleaks/bandit). Listed as UNKNOWN.
- [x] Changes stay within "fix blockers + remove verified dead code + correct false copy".
- [x] Full suite green on the final (uncommitted) tree.
