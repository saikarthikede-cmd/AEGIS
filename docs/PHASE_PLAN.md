# Phase Plan

Canonical phase numbering for AEGIS, aligned to the **Master Engineering Directive**
(`AEGIS-MASTER-ENGINEERING-001`). Phase 0 is the foundation.

> The repository previously used an offset numbering (foundation = "Phase 1"). All
> docs and code comments now use the directive numbering below.

## Phase map

| Phase | Name | Objective | Status |
|---|---|---|---|
| **0** | Repository assessment & foundation | Shell, backend, encrypted storage, workspaces, audit, health | ✅ Complete |
| **1** | Document ingestion & local knowledge | Upload, validate, parse PDF/DOCX/TXT, chunk, provenance, dedupe | ✅ Complete |
| **2** | Local intelligence & context engine | Embeddings, FAISS retrieval, semantic search, context assembly | ✅ Complete |
| **3** | Privacy engine, policy & Strict Local Mode | PII/secret detection, redaction, tokenization, deterministic policy | ✅ Complete |
| **4** | Controlled external access & multi-agent | One provider, gateway, approval binding, agents, result broker | ✅ Complete (dormant/fail-closed) |
| **5** | Integration, validation & release | E2E workflow, security suite, packaging, demo | 🟡 In progress (backend E2E/security, sidecar, NSIS build and installed-app smoke complete; G5 pending) |
| **6** | User-facing workflow completion | Implement all current desktop workflows using local APIs | 🟢 Implemented; all 12 routes have pages (incl. the v1.2 Ask one-screen flow); Playwright E2E + axe pass; manual desktop verification pending |

## Phase 1 — remaining work

| Item | Status |
|---|---|
| Structure-aware hierarchical chunking | ✅ Done |
| Duplicate-document handling on `sha256` | ✅ Done |
| Heading/section extraction (Markdown ATX, DOCX styles) | ✅ Done |
| Isolated-worker parsing with timeout | ✅ Done (`document_engine/parser_worker.py`; hard timeout) |
| OCR for scanned/image-only PDFs | ⬜ Out of scope (reported as empty) |

## Phase 2 — verified work

| Item | Status |
|---|---|
| `EmbeddingProvider` protocol + fastembed (`bge-small-en-v1.5`, 384-dim) | ✅ |
| Hash-pinned explicit model provisioning (no implicit download) | ✅ |
| FAISS `VectorIndex`, encrypted atomic workspace artifact | ✅ |
| Semantic search + provenance; stale-index detection | ✅ |
| Context assembly (real tokenizer budget, dedupe, source refs) | ✅ |
| `/intelligence/model|index|search|context` endpoints | ✅ |

## Phase 3 — verified work

| Item | Status |
|---|---|
| Local deterministic PII/secret detection + encrypted reports | ✅ Done |
| Irreversible redaction + reversible tokenization + encrypted token map | ✅ Done |
| Classification tiers + approval model | ✅ Done (ADR-007) |
| Deterministic default-deny policy engine + Strict Local Mode | ✅ Done |
| `GET /policies`, `POST /policies/evaluate` (dry run) | ✅ Done |

## Phase 4 — verified work (dormant)

| Item | Status |
|---|---|
| Groq adapter + single gateway (exact-bytes, allowlisted host) | ✅ Done |
| Tauri-mediated Ed25519 approval (single-use, expiring, hash-bound) | ✅ Done |
| Exact-payload preview + encrypted preview storage | ✅ Done |
| Approvals revoked + previews destroyed on delete | ✅ Done |
| Two agents + result broker + response validation | ✅ Done |
| Windows Credential Manager credential store | ✅ Done |
| Egress default OFF; execute fails closed | ✅ Done |

## Phase 5 — verified work (integration & release)

| Item | Status |
|---|---|
| Backend E2E workflow + negative controls | ✅ Done |
| Leakage + encrypted-artifact regression suite | ✅ Done |
| Prompt-injection + untrusted-response regression | ✅ Done |
| Packaged token lifecycle (in-memory, no dev token) | ✅ Done |
| PyInstaller onedir sidecar (Windows x64) | ✅ Built + smoke-tested |
| Tauri release sidecar launch + readiness probe | ✅ Implemented |
| NSIS installer + installed-app smoke | ✅ Passed (isolated per-user) |
| Local performance baseline + demo guide | ✅ Done |
| Playwright desktop UI suite + axe accessibility scans | ✅ 12 mocked + 4 real-backend tests pass locally; wired into CI and `scripts/test.ps1` |
| Live provider request | ✅ Passed (G4, one synthetic request) |

See ADR-002 (fastembed), ADR-004 (provider), ADR-006 (chunking/embedding/vector), ADR-007 (privacy/policy), ADR-008 (gateway/approval).

## Phase 6 — user-facing workflow completion (in progress)

| Item | Status |
|---|---|
| Documents screen: upload, parse, list, inspect extracted text/chunks, delete | 🟡 Implemented (frontend; typecheck/build + unit tests) |
| Intelligence screen: model status, index build, semantic search, context assembly | 🟡 Implemented (frontend; typecheck/build) |
| Privacy Center: scan report + sanitize (redact/tokenize) | 🟡 Implemented (frontend; typecheck/build) |
| Audit Center: metadata-only event review + chain verify | 🟡 Implemented (frontend + read-only `GET /audit/events` and `/audit/verify`) |
| Agent Manager / Task Monitor / Results screens | 🟡 Implemented; manual verification pending |

Phase 6 adds no security-control changes and no provider transmission. It connects the
current desktop workflows to existing local APIs. The Audit Center adds two read-only,
token-authenticated endpoints for metadata-only event review and chain verification.
External egress remains disabled by default. Task monitoring is synchronous execution
history, not a live scheduler.

| Agent Manager | Fixed agent registry via authenticated `GET /agents`; no prompts exposed | Done |
| Task Monitor | Synchronous approved execution attempts persisted as metadata-only task runs; blocked/failed/completed states | Done |
| Results | Workspace-scoped metadata index backed by task runs; full response remains in encrypted blob store | Done |

These changes add a new `task_runs` metadata table (`0009_task_runs`), an authenticated
read-only agent registry, task-history/result-summary routes, and execution lifecycle
recording. No task request or result body is stored in SQLite. Egress remains disabled
by default, and blocked attempts are recorded as blocked without network I/O.

## Approval gates

| Gate | Scope | Status |
|---|---|---|
| G0 | Architecture, directory structure, existing-code reuse, dependencies, initial scope | ✅ Approved 2026-12-03 |
| G1 | Document schema changes (chunking, dedupe) or new file formats | ✅ Approved 2026-12-03 |
| G2 | Breaking embedding/vector schema changes, new model runtime, retention changes | ✅ Approved 2026-12-03 |
| G3 | Privacy-engine scope, classification/approval model, fail-closed behaviour | ✅ Approved 2026-12-03 |
| G4 | Enable any outbound external provider integration / first live request | ✅ Exercised 2026-12-04 (one synthetic request via `scripts/smoke_live_provider.py`; egress still defaults OFF) |
| G5 | Release approval | Pending (packaging smoke-tested; awaiting sign-off) |

## Delivery windows (target, not guarantee)

| Period | Objective |
|---|---|
| Dec 3–6 | Phase 0 assessment and foundation |
| Dec 7–13 | Phase 1 ingestion |
| Dec 14–19 | Phase 2 local intelligence |
| Dec 20–25 | Phase 3 privacy and policy |
| Dec 26–31 | Phase 4 controlled external workflow |
| Jan 1–7 | Phase 5 integration, validation and demo |

If a critical security or integration issue threatens the deadline: report it, explain
impact, recommend reduced scope, preserve the security boundary, and ask for approval.
Never disable a security control silently.
