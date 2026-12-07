# Phase A — Intent vs Reality

Reconstructed from the repository's own intent sources (read in full). No claim here is
invented; every row cites a file that exists.

Intent sources reviewed (VERIFIED, read):
- `README.md`, `FLOW.md`
- `docs/PRD.md`, `docs/PRODUCT_OVERVIEW.md`, `docs/IMPLEMENTATION_STATUS.md`, `docs/PHASE_PLAN.md`, `docs/CHANGELOG.md`
- `docs/DECISIONS.md`, `docs/DECISIONS/ADR-001…008`
- `docs/manual-testing/MANUAL_TEST_GUIDE.md`

## A1/A2. Intended features and their actual state

| # | Intended feature / requirement | Source | Status | Evidence | Gap |
|---|---|---|---|---|---|
| 1 | Workspace create/list/rename/delete with isolation | PRD FR-1 | DONE | `workspace/service.py`; `integration/test_workspaces_api.py` (7), `test_workspace_service.py` (5) | — |
| 2 | Upload PDF/DOCX/TXT, validate type/size, hash, dedupe | PRD FR-2 | DONE | `document_engine/validation.py`, `service.py`; `unit/test_document_validation.py` (12), `integration/test_documents_api.py` (9) | — |
| 3 | Local parsing with provenance | PRD FR-2 | DONE | `parsers/{pdf,docx,base}.py`; `unit/test_pdf_parser.py`, `test_docx_parser.py`, `test_text_parser.py` | In-process (no isolated worker/OCR) — documented |
| 4 | Structure-aware chunking | PRD FR-3 | DONE | `document_engine/chunker.py`; `unit/test_chunker.py` (10), `integration/test_document_chunking.py` (6) | — |
| 5 | Local embeddings + FAISS index + semantic search | PRD FR-3 | DONE | `local_intelligence/`; `unit/test_vector_index.py`, `test_embeddings_context.py`, `integration/test_local_intelligence.py`, `test_intelligence_api.py` | Model is a separate explicit download; index rebuilt per workspace |
| 6 | Context assembly with provenance + token budget | PRD FR-5 | DONE | `local_intelligence/context.py`; `test_embeddings_context.py` | Cumulative disclosure ledger NOT implemented |
| 7 | Privacy detection (regex/validators/entropy) | PRD FR-4 | DONE | `privacy_engine/detectors.py`; `unit/test_privacy_detectors.py` (17) | Pattern-based, not exhaustive; no LLM detector |
| 8 | Irreversible redaction + reversible tokenization + encrypted token map | PRD FR-4 | DONE | `privacy_engine/{sanitizer,tokenmap}.py`; `unit/test_sanitizer.py` (10), `integration/test_privacy_sanitization.py` (6) | — |
| 9 | Deterministic default-deny policy engine + Strict Local Mode | PRD FR-6 | DONE | `policy_engine/engine.py`; `unit/test_policy_engine.py` (15), `integration/test_policy_api.py` (7) | — |
| 10 | Provider gateway: exact-payload approval, hash binding, dormant egress | PRD FR-7 | DONE (dormant) | `provider_gateway/`; `unit/test_provider_gateway.py` (8), `integration/test_approval_api.py` (4), `test_e2e_workflow.py` | Live path exercised once (G4, synthetic); egress OFF by default |
| 11 | Tauri-mediated Ed25519 approval | PRD FR-7 | DONE | `provider_gateway/approval_signatures.py`, `frontend/src-tauri/src/lib.rs`; signature tests | Per-process key (documented) |
| 12 | Two agents + result broker + response validation | PRD FR-8 | PARTIAL | `orchestrator/agents.py` (used for allowlist/prompt), `result_broker.py`, `response_validation.py` | `orchestrator/orchestrator.py:execute_agent_task` is **never called** — superseded by `provider_gateway/execution.py`. No task decomposition/execution tracking |
| 13 | Hash-chained metadata audit | PRD FR-9 | DONE | `audit_engine/`; `integration/test_audit_chain.py` (3) | No remote anchoring (documented) |
| 14 | Encrypted storage + DPAPI key custody | PRD O8 | DONE | `encrypted_storage/`; `unit/test_crypto.py`, `test_blob_store.py`, `test_keyring.py` , `security/test_workspace_isolation.py` | SQLite not encrypted (metadata only, documented) |
| 15 | Local API auth + host/CORS hardening | PRD NFR | DONE | `api/dependencies.py`, `main.py`; `security/test_api_security.py` (9) | No rate limiting (documented) |
| 16 | Windows installer bundling the backend sidecar | PRD NFR / DEPLOYMENT | DONE | `packaging/`, `scripts/package.ps1`; isolated installed-app smoke passed | Not code-signed; G5 release approval pending |
| 17 | React UI for the full workflow (Documents/Intelligence/Privacy/Results/Audit) | PRD acceptance / DEMO | PARTIAL | `frontend/src/app/App.tsx` routes exist; 7 are `PlaceholderPage` | UI screens for parse/retrieve/privacy/results/audit are placeholders; backend APIs exist |
| 18 | Accessibility: keyboard-operable approval controls, readable contrast | PRD NFR | PARTIAL | labels/roles present (`ui.tsx`, `ConfirmDialog.tsx`, `ErrorBanner`); no axe run in repo | No automated a11y test; keyboard focus not formally verified |

## A3. Scope creep / orphans

| Item | Category | Location | Decision |
|---|---|---|---|
| `orchestrator/orchestrator.py::execute_agent_task` | UNPLANNED (superseded) | `backend/app/orchestrator/orchestrator.py` | ASK — real logic, zero callers; the gateway path (`execution.py`) is what the API uses. Removing needs owner sign-off because it is referenced in docs as the "orchestrator entry point". |
| `gateway.py::canonical_payload_bytes`, `gateway.py::payload_hash` | UNPLANNED (dead) | `backend/app/provider_gateway/gateway.py` | REMOVED in this audit (no callers, no dynamic refs, not in tests). |
| `registry.py::list_providers` | UNPLANNED (dead) | `backend/app/provider_gateway/registry.py` | REMOVED in this audit. |
| `document_engine/service.py::read_original`, `set_status` | UNPLANNED (dead) | `backend/app/document_engine/service.py` | ASK — plausible future use; zero callers now. Flagged, not removed. |
| `validation.py::SUPPORTED_MEDIA_TYPES` | UNPLANNED (dead export) | `backend/app/document_engine/validation.py` | ASK (public constant; low cost to keep). |
| `contracts.py::VectorIndex` protocol | UNPLANNED (unused protocol) | `backend/app/local_intelligence/contracts.py` | KEEP — intentional extension point documented in ADR-006. |
| `InMemoryCredentialStore` | test double | `backend/app/provider_gateway/credentials.py` | KEEP — used by tests; explicitly a test double. |
| Empty `except` classes `PolicyDeniedError`, `SecurityUnavailableError`, `ValidationError`, `PayloadTooLargeError` | UNPLANNED (dead) | `backend/app/core/exceptions.py` | ASK — unused error types; low risk but part of a public-ish error vocabulary. |

Net: the app is far more built than "Phase 0/1". The **backend** implements Phases 0–4
end to end and is well tested. The main intent gap is **UI surface**: several workflow
screens are honest placeholders.
