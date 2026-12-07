# Phase C — Full Application Inventory and Static Analysis

## C1. Inventory

### Entry points
| Entry | File | Notes |
|---|---|---|
| Backend ASGI app | `backend/app/main.py::create_app` / `app = create_app()` | imported by uvicorn |
| Backend CLI/module | `backend/app/__main__.py` | `python -m app`; frozen-aware |
| Packaged sidecar entry | `packaging/aegis_backend_entry.py` | calls `app.__main__.main` |
| Embedding provisioning CLI | `backend/app/local_intelligence/model_provisioning.py::main` | `aegis-provision-embedding-model` |
| Desktop shell | `frontend/src-tauri/src/main.rs` → `aegis_lib::run` | spawns sidecar in release |
| Frontend SPA root | `frontend/src/main.tsx` → `App` | HashRouter |

### Frontend routes/pages (VERIFIED `frontend/src/app/App.tsx`)
| Route | Component | Reachable via nav? | State |
|---|---|---|---|
| `/` | `DashboardPage` | yes | real |
| `/workspaces` | `WorkspacesPage` | yes | real |
| `/documents` | `PlaceholderPage` | yes | placeholder |
| `/intelligence` | `PlaceholderPage` | yes | placeholder |
| `/privacy` | `PlaceholderPage` | yes | placeholder |
| `/agents` | `PlaceholderPage` | yes | placeholder |
| `/approvals` | `ApprovalPage` | yes | real |
| `/tasks` | `PlaceholderPage` | yes | placeholder |
| `/results` | `PlaceholderPage` | yes | placeholder |
| `/audit` | `PlaceholderPage` | yes | placeholder |
| `/settings` | `SettingsPage` | yes | real |

### Backend endpoints (VERIFIED `backend/app/api/routes/*`, all prefixed `/api/v1`)
| Method + path | Auth | Handler |
|---|---|---|
| `GET /health` | none | `health.health` |
| `POST/GET /workspaces`; `GET/PATCH/DELETE /workspaces/{id}` | token | `workspaces.*` |
| `POST/GET /workspaces/{id}/documents`; `POST {doc}/parse`; `GET {doc}/content`; `GET {doc}/chunks`; `GET/DELETE {doc}` | token | `documents.*` |
| `GET /workspaces/{id}/intelligence/model`; `POST /index`; `POST /search`; `POST /context` | token | `intelligence.*` |
| `POST /workspaces/{id}/documents/{doc}/privacy/scan`; `POST /sanitize`; `GET /sanitized`; `GET /report` | token | `privacy.*` |
| `GET /policies`; `POST /policies/evaluate` | token | `policy.*` |
| `POST /approvals/desktop-key`; `POST /preview`; `POST /{id}/approve`; `POST /{id}/execute`; `POST /{id}/reject` | token | `approvals.*` |
| `GET /providers/groq`; `PUT/DELETE /providers/groq/credential` | token | `providers.*` |
| `GET /workspaces/{id}/results/{result_id}` | token | `results.*` |

### Data stores (VERIFIED migrations `0001`–`0008`)
- SQLite `%LOCALAPPDATA%\AEGIS\aegis.db`: `workspaces`, `documents`, `approvals`, `audit_events`, `alembic_version`. WAL, `foreign_keys=ON`, `BEGIN IMMEDIATE`.
- Encrypted blobs `%LOCALAPPDATA%\AEGIS\blobs\<workspace-id>\` (AES-256-GCM).
- Keyring `%LOCALAPPDATA%\AEGIS\secrets\` (DPAPI).
- Model cache `%LOCALAPPDATA%\AEGIS\models\fastembed\`.

### UI interactive elements (static inventory, VERIFIED by reading JSX)
| Route | Element | File:line | Handler |
|---|---|---|---|
| / | Refresh | `DashboardPage.tsx:36` | `refresh()` (health) |
| / | Manage workspaces / Create workspace | `DashboardPage.tsx:139,153` | `Link` → `/workspaces` |
| /workspaces | New workspace | `WorkspacesPage.tsx:70` | toggles form |
| /workspaces | Create workspace (submit) | `WorkspacesPage.tsx:122` | `handleCreate` → POST /workspaces |
| /workspaces | Cancel | `WorkspacesPage.tsx:115` | closes form |
| /workspaces | name (rename) | `WorkspacesPage.tsx:169` | inline rename |
| /workspaces | Save rename | `WorkspacesPage.tsx:161` | `handleRename` → PATCH |
| /workspaces | Delete | `WorkspacesPage.tsx:193` | opens ConfirmDialog |
| /workspaces | Confirm delete | `ConfirmDialog.tsx:43` | `handleDelete` → DELETE |
| /workspaces | Cancel/Close dialog | `ConfirmDialog.tsx:37` / Esc | closes |
| /approvals | Refresh | `ApprovalPage.tsx:195` | `reload()` |
| /approvals | Store securely | `ApprovalPage.tsx:225` | PUT credential |
| /approvals | Remove credential | `ApprovalPage.tsx:218` | DELETE credential |
| /approvals | Build sanitized preview | `ApprovalPage.tsx:256` | POST /approvals/preview |
| /approvals | Approve this exact payload | `ApprovalPage.tsx:282` | Tauri sign → POST approve |
| /approvals | Reject | `ApprovalPage.tsx:283` | POST reject |
| /approvals | Send approved request | `ApprovalPage.tsx:284` | POST execute (disabled while egress off) |
| /settings | (read-only rows) | `SettingsPage.tsx` | none |
| global | nav links | `AppLayout.tsx:34` | router |
| global | Backend Retry | `ui.tsx:88` | `onRetry` when provided |

No element found statically is unreachable; every nav route resolves (placeholders are intentional). No Playwright crawler exists (deferred); the dynamic half of F1 is therefore **UNKNOWN** for the packaged app — recorded in the verdict.

### Env vars (VERIFIED `config.py`, `.env.example`)
`AEGIS_ENVIRONMENT, OPERATING_MODE, HOST, PORT, DATA_DIR, DEV_MODE, LOG_LEVEL, EMBEDDING_MODEL(+CACHE), EXTERNAL_EGRESS_ENABLED, GROQ_MODEL, GROQ_REASONING_EFFORT, MAX_UPLOAD_MB, EXTRA_ORIGINS, ALLOW_NON_LOOPBACK_BIND, ALLOW_FILE_KEY, API_TOKEN`. All read; all documented.

## C2. Static analysis (commands + results)

| Tool | Command | Result |
|---|---|---|
| ruff (E,F,I,UP,B,SIM) | `python -m ruff check backend` | **All checks passed** |
| ruff dead/comment | `ruff check backend --select F401,F841,ERA001,B,SIM` | clean |
| vulture | `python -m vulture backend/app --min-confidence 80` | **no output** (nothing ≥80) |
| vulture 60 | `--min-confidence 60` | mostly false positives (route handlers, pydantic fields); real hits in Phase D |
| deptry | `python -m deptry backend` | 12 findings (see below) |
| tsc | `npm run typecheck` (frontend) | clean |
| vitest | `npm run test` | 12 passed |
| vite build | `npm run build` | built (~303 kB js / 95 kB gz) |
| cargo | `cargo check --locked` | clean |
| pip-audit | `pip_audit` | no known vulnerabilities |
| npm audit | `npm audit --omit=dev` | 0 vulnerabilities |

### deptry findings (triage)
- `DEP003` starlette/numpy/huggingface_hub imported but declared transitively → **justified**: these are real runtime imports; they are pinned transitively via fastapi/faiss/fastembed. Adding them as direct pins is a **backlog** hygiene item, not a release blocker.
- `DEP002` python-multipart, pytest-asyncio, pytest-cov, ruff, pip-audit, pyinstaller "defined but not used" → **false positives**: python-multipart is required by FastAPI file uploads (used at runtime, not imported by name); the rest are dev/packaging tools. No action.

### Not run (explicitly)
- ESLint: **not configured** in the repo (no config file). UI lint is limited to `tsc`. Recorded as a gap.
- knip / madge / jscpd: not installed; `npx` refused non-interactive install. Manual import review done instead (frontend has 24 source files; all imported).
- gitleaks/trufflehog: not installed. Manual secret grep run (Phase H).
- bandit/semgrep/trivy: not installed. Manual review + pip-audit/npm audit done.
