# Phase D — Dead Code and Unwanted Code

Method: `ruff` (F401/F841/ERA001/B/SIM), `vulture --min-confidence 60/80`, plus
manual call-graph verification (grep for every symbol, dynamic-reference check,
full-repo search incl. tests/scripts/docs). Baselines: ruff clean; vulture ≥80 empty.

For each candidate: confirmed no callers, no dynamic references (`getattr`/reflection),
not referenced in tests, scripts, YAML, or docs; then either removed and re-tested, or
marked ASK/BACKLOG.

| # | Item | Location | Category | Evidence it's unused | Dynamic-ref check | Action |
|---|---|---|---|---|---|---|
| D1 | `canonical_payload_bytes()` | `provider_gateway/gateway.py:57` | unused function | grep: only definition; not exported via `__init__` | none | **DELETED** |
| D2 | `payload_hash()` | `provider_gateway/gateway.py:64` | unused function | grep: only definition | none | **DELETED** |
| D3 | `list_providers()` | `provider_gateway/registry.py:20` | unused function | grep: only definition | none | **DELETED** |
| D4 | `execute_agent_task()` | `orchestrator/orchestrator.py:26` | superseded code | grep: no callers in app or tests | referenced in docs | **ASK** (real logic; removal needs owner sign-off) |
| D5 | `read_original()` | `document_engine/service.py:174` | unused function | grep: only definition | none | **ASK** (plausible future download endpoint) |
| D6 | `set_status()` | `document_engine/service.py:312` | unused function | grep: only definition (parse_document sets status inline) | none | **ASK** |
| D7 | `SUPPORTED_MEDIA_TYPES` | `document_engine/validation.py:24` | unused export | grep: only definition; tests import `PDF/DOCX/TXT` instead | none | **ASK** (public constant) |
| D8 | `PolicyDeniedError`, `SecurityUnavailableError`, `ValidationError`, `PayloadTooLargeError` | `core/exceptions.py:42-69` | unused classes | grep: no `raise`; handlers key off status codes | none | **ASK** (error vocabulary) |
| D9 | `VectorIndex` protocol | `local_intelligence/contracts.py:37` | unused protocol | no `isinstance`/annotation use | intentional extension point (ADR-006) | **KEEP** |
| D10 | `InMemoryCredentialStore` | `provider_gateway/credentials.py:114` | test double | used only by `test_provider_gateway.py` | documented test double | **KEEP** |
| D11 | `database.py::REPO_ROOT` | `core/database.py:31` | possibly-unused module constant | not referenced in file after refactor | none | **ASK** (harmless re-export) |

## Verification performed before deletion
- No dynamic imports/reflection for the three deleted functions (searched `getattr`,
  `importlib`, string names).
- Full-repo search incl. `*.py,*.ts,*.tsx,*.rs,*.yml,*.json,*.md,*.ps1`.
- After deletion: `ruff check` clean; `pytest backend/tests/unit/test_provider_gateway.py`
  and the full suite re-run (Phase Q).

## Totals
- **Deleted:** 3 functions, ~14 lines (2 in `gateway.py`, 1 in `registry.py`).
- **Dependencies removed:** none.
- **ASK (owner decision):** D4, D5, D6, D7, D8, D11.
- **Kept (justified):** D9, D10.

No unused files, routes, packages, or assets were found. `frontend/src-tauri/gen/` is
generated and git-ignored (confirmed `git check-ignore`).
