# System Architecture

Status: Phases 0–5 implemented for the v1.2 limited pilot (release candidate). Sections marked **Planned** are not implemented. (Phase numbers follow the Master Engineering Directive; Phase 0 = foundation.) The clean-PC walkthrough, native approval box and a real provider send are not yet verified by a person; use made-up data only.

## 1. Architectural style

A **modular monolith**: one FastAPI process, a thin desktop shell, and clear internal module boundaries. No microservices, no message broker, no Kubernetes. Modules communicate through explicit Python interfaces so a future split is possible without redesigning security boundaries.

**Security rule:** all security-critical decisions execute in the backend. The React UI renders state and requests decisions; it never asserts safety.

## 2. Deployment view

```
┌──────────────────────────── Windows desktop ────────────────────────────┐
│  Tauri 2 (WebView2)                                                     │
│    └── React 19 + TypeScript + Tailwind                                  │
│          │  HTTP 127.0.0.1:8765, X-AEGIS-Token                           │
│          ▼                                                              │
│  FastAPI (uvicorn) ── owns policy, privacy, crypto, audit                │
│    ├── SQLite (metadata, Alembic)                                        │
│    ├── DPAPI keyring (master key, API token)                             │
│    └── Encrypted blob store (AES-256-GCM)                                │
│                                                                         │
│  Packaged: Tauri launches bundled PyInstaller backend sidecar                │
│                                                                         │
│  Gateway (dormant, egress OFF) ──HTTPS──▶ allowlisted external provider  │
└─────────────────────────────────────────────────────────────────────────┘
```

## 3. Logical components

| Component | Responsibility | Status |
|---|---|---|
| Desktop shell | Window, token provisioning in dev, webview | Implemented |
| API layer | Versioned routes, validation, auth dependency, middleware | Implemented |
| Workspace manager | Workspace lifecycle, isolation, deletion semantics | Implemented |
| Encrypted storage | DPAPI key custody, HKDF subkeys, AES-GCM blob store | Implemented |
| Audit engine | Append-only hash-chained metadata events + cumulative disclosure ledger | Implemented (0010, metadata-only, R11 byte cap) |
| Document engine | Validate, parse, extract, chunk, provenance | Implemented; parsers run in spawned worker with hard timeout (no OS memory sandbox) |
| Local intelligence | Chunk, embed, index, retrieve | Implemented (Phase 2) |
| Privacy engine | Detect, redact, tokenize, report | Implemented (Phase 3): detection, reports, redaction and tokenization |
| Policy engine | Deterministic disclosure authority | Implemented (Phase 3) |
| Context engine | Retrieval, sanitization, per-agent packages | Implemented; task decomposition remains out of scope for this pilot |
| Provider gateway | Sole egress path, approval binding, payload hashing | Implemented (Phase 4); disabled by default |
| Result broker | Response association and isolation | Implemented (Phase 4) |
| Response validation | Untrusted-output inspection, evidence checks | Implemented (Phase 4) |
| Orchestrator | Task decomposition, agent coordination | Partial (Phase 4): manual agent execution |

## 4. Module dependency map (target)

```
api ──▶ workspace ──▶ encrypted_storage
 │          └───────▶ audit_engine
 ├──▶ document_engine ──▶ encrypted_storage, audit_engine
 ├──▶ local_intelligence ──▶ document_engine
 ├──▶ privacy_engine ──▶ audit_engine
 ├──▶ context_engine ──▶ local_intelligence, privacy_engine
 ├──▶ policy_engine ──▶ workspace, context_engine
 ├──▶ orchestrator ──▶ context_engine, agents
 ├──▶ provider_gateway ──▶ policy_engine, encrypted_storage
 ├──▶ result_broker ──▶ agents
 └──▶ response_validation ──▶ local_intelligence
```

Rules:
- `policy_engine` never imports `api`.
- `provider_gateway` cannot be imported by the UI path; only the orchestrator calls it.
- `encrypted_storage` has no knowledge of documents or policies.
- Modules receive dependencies explicitly (constructor/function arguments), which keeps tests isolated.

## 5. Runtime and process model

- Single uvicorn process, loopback only.
- SQLite in WAL mode with `foreign_keys=ON` and a 30 s busy timeout.
- Startup is fail-closed: keyring, migrations and token must succeed or the app refuses to serve.
- Dev mode adds a plaintext dev token and Vite origin; it is not a production configuration.

## 6. Technology decisions

| Layer | Choice | Rationale |
|---|---|---|
| Desktop | Tauri 2.13 | Small footprint, WebView2, no bundled Chromium |
| UI | React 19.3, TypeScript 5.9, Vite 7.3, Tailwind 4.3 | Mature ecosystem, fast builds |
| Backend | Python 3.13, FastAPI 0.165, Pydantic 2.14 | Typed validation, async-ready |
| DB | SQLite + SQLAlchemy 2.1 + Alembic 1.20 | Local, transactional, migratable |
| Crypto | `cryptography` 51 AES-256-GCM + HKDF; DPAPI for key custody | Established primitives, OS-bound keys |
| Embeddings | fastembed (ONNX) — implemented (Phase 2) | Avoids ~2 GB PyTorch; CPU-friendly (ADR-002) |
| Vector index | FAISS — implemented (Phase 2) | Baseline per spec; behind a `VectorIndex` protocol |
| Privacy | Custom deterministic recognizers + Presidio (spaCy `en_core_web_md`, `PERSON` only) — implemented (v1.2) | Offline, fail-closed; no egress |
| Provider | OpenAI-compatible adapter — implemented; Groq, Google Gemini, OpenRouter, OpenAI | Fixed hosts per provider; exact-bytes approval |

## 7. Repository layout (actual)

```
backend/app/
  api/{routes,dependencies.py}
  core/{database,exceptions,lifecycle,logging}.py
  config.py, main.py
  encrypted_storage/{crypto,dpapi,keyring,blob_store}.py
  workspace/{models,schemas,service}.py
  document_engine/{models,schemas,service,validation,chunker}.py
  document_engine/parsers/{base,registry,docx,pdf}.py
  local_intelligence/{contracts,embeddings,vector_index,service,context,model_provisioning}.py
  privacy_engine/{contracts,detectors,service,schemas,tokenmap}.py
  policy_engine/{contracts,engine,schemas}.py
  provider_gateway/{contracts,credentials,openai_compatible,registry,gateway,approval_models,approval_service,approval_signatures,preview_service,execution,result_broker,response_validation,schemas}.py
  orchestrator/{agents,schemas,history_schemas,task_models,task_service}.py
  audit_engine/{models,service}.py
backend/migrations/versions/{0001_initial,0002_documents,0003_document_chunks,0004_workspace_classification,0005_approvals,0006_approval_proof,0007_approval_context,0008_approval_sources,0009_task_runs,0010_disclosure_ledger,0011_app_settings}.py
backend/tests/{unit,integration,security}
frontend/src/{app,components,hooks,layouts,lib,pages,services,styles,types}
frontend/src-tauri/{src,capabilities,icons}
docs/{DECISIONS,...}
scripts/{setup,dev,backend,test}.ps1
```

Empty placeholder modules from the original blueprint were intentionally not created. Modules appear when implemented.

## 8. Current request path

```
Browser/Tauri → CORS → Host validation → size limit → security headers
→ FastAPI route → token dependency → service → SQLAlchemy/BlobStore
→ JSON response (+ X-Request-ID)
```

## 9. External request path (Phase 4 — implemented, dormant)

```
Orchestrator → Context Engine → Privacy Engine → Policy Engine
→ payload hash + approval record → (human approves exact hash in Tauri)
→ Gateway re-derives hash, re-runs policy, verifies approval
→ HTTPS provider call (only when egress is explicitly enabled) → Result Broker → Validation
```

Any mismatch at the gateway aborts the request; nothing is sent. In the committed
configuration egress is OFF and `POST /approvals/{id}/execute` fails closed.

## 10. Scaling and extension points

- `EmbeddingProvider`, `VectorIndex`, `DocumentParser`, `ProviderAdapter`, `Agent` are explicit protocols.
- Replacing FAISS or the embedding model must not change retrieval contracts or provenance shape.
- Adding a provider must not change policy or approval semantics.
