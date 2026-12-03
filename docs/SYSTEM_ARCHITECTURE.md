# System Architecture

Status: Phase 1 (foundation). Sections marked **Planned** are not implemented.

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
│  Future: provider gateway ──HTTPS──▶ allowlisted external provider      │
└─────────────────────────────────────────────────────────────────────────┘
```

## 3. Logical components

| Component | Responsibility | Status |
|---|---|---|
| Desktop shell | Window, token provisioning in dev, webview | Implemented |
| API layer | Versioned routes, validation, auth dependency, middleware | Implemented |
| Workspace manager | Workspace lifecycle, isolation, deletion semantics | Implemented |
| Encrypted storage | DPAPI key custody, HKDF subkeys, AES-GCM blob store | Implemented |
| Audit engine | Append-only hash-chained metadata events | Implemented |
| Document engine | Validate, parse, extract, provenance | Planned (Phase 2) |
| Local intelligence | Chunk, embed, index, retrieve | Planned (Phase 3) |
| Privacy engine | Detect, redact, tokenize, report | Planned (Phase 4) |
| Context engine | Task packages, agent scoping, disclosure aggregation | Planned (Phase 5) |
| Policy engine | Deterministic disclosure authority | Planned (Phase 5) |
| Orchestrator | Task decomposition, agent coordination | Planned (Phase 7) |
| Provider gateway | Sole egress path, approval binding, payload hashing | Planned (Phase 6) |
| Result broker | Response association and isolation | Planned (Phase 7) |
| Response validation | Untrusted-output inspection, evidence checks | Planned (Phase 7) |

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
- SQLite in WAL mode with `foreign_keys=ON` and a 5 s busy timeout.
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
| Embeddings | fastembed (ONNX) — **Phase 3** | Avoids ~2 GB PyTorch; CPU-friendly (ADR-002) |
| Vector index | FAISS — **Phase 3** | Baseline per spec; behind an abstraction |
| Privacy | Presidio + custom recognizers — **Phase 4** | Maintained detectors; no egress |
| Provider | OpenAI-compatible adapter — **Phase 6** | Covers Groq/OpenRouter free tiers and xAI Grok (ADR-004) |

## 7. Repository layout (actual)

```
backend/app/
  api/{routes,dependencies.py}
  core/{database,exceptions,lifecycle,logging}.py
  config.py, main.py
  encrypted_storage/{crypto,dpapi,keyring,blob_store}.py
  workspace/{models,schemas,service}.py
  audit_engine/{models,service}.py
backend/migrations/versions/0001_initial.py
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

## 9. Planned external request path (Phase 6)

```
Orchestrator → Context Engine → Privacy Engine → Policy Engine
→ payload hash + approval record → (human approves exact hash)
→ Gateway re-derives hash, re-runs policy, verifies approval
→ HTTPS provider call → Result Broker → Validation
```

Any mismatch at the gateway aborts the request; nothing is sent.

## 10. Scaling and extension points

- `EmbeddingProvider`, `VectorIndex`, `DocumentParser`, `ProviderAdapter`, `Agent` are planned protocols.
- Replacing FAISS or the embedding model must not change retrieval contracts or provenance shape.
- Adding a provider must not change policy or approval semantics.
