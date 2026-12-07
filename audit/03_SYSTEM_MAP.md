# Phase C — System Map (inventory + request/data flow)

Full inventory is in `04_STATIC_ANALYSIS.md` §C1. This file adds the flow diagram and
coverage statement.

## Coverage statement

Reviewed **every** application source file:

- Backend: 76 `.py` files under `backend/app/` and `backend/migrations/` — all read.
- Backend tests: 38 test files — counts per file verified.
- Frontend: 24 `.ts/.tsx` files under `frontend/src/` — all read.
- Tauri: `lib.rs`, `main.rs`, `build.rs`, `Cargo.toml`, `tauri.conf.json`, `capabilities/default.json` — all read.
- Scripts: `scripts/*.ps1`, `scripts/*.py` — all read.
- CI: `.github/workflows/ci.yml` — read.
- Docs: 25 `.md` — reviewed for claims vs code.
- Packaging: `packaging/*` — read.

## Request and data flow

```mermaid
flowchart TD
  UI["React + TS (Tauri WebView, HashRouter)"] -->|"HTTP loopback + X-AEGIS-Token"| API["FastAPI /api/v1"]
  TAURI["Tauri 2 (Rust)"] -->|"release: spawn sidecar + env token"| API
  TAURI -->|"Ed25519 sign challenge (native confirm)"| API

  subgraph Backend
    API --> MW["Middleware: Host allowlist, size limit, CORS, headers"]
    MW --> WS["workspace / documents / intelligence / privacy / policy / approvals / providers / results"]
    WS --> DB[("SQLite metadata (Alembic 0001-0008)")]
    WS --> BLOB[("Encrypted blobs AES-256-GCM (per-workspace HKDF)")]
    WS --> IDX[("FAISS index (encrypted artifact)")]
    EVAL["policy_engine.evaluate (pure, default-deny)"] --> GATE
    GATE["provider_gateway.transmit (only egress)"] --> POL["re-check policy + approve exact bytes"]
    GATE --> CRED["Windows Credential Manager"]
    GATE --> AUD["audit hash chain"]
  end

  GATE -->|"only if AEGIS_EXTERNAL_EGRESS_ENABLED=true AND valid approval"| GROQ["Groq HTTPS (allowlisted host)"]
  GROQ --> BROKER["result_broker (encrypted)"] --> VALID["response_validation"]
  KEY["DPAPI keyring (master key)"] --> BLOB
  KEY --> IDX
```

## Disclosure control flow (the security-critical path)

`preview_service.create_preview`: retrieve (workspace-scoped FAISS) → assemble context
(`[Source N]` labels) → detect → sanitize (redact secrets / tokenize PII) → re-detect
residual secrets → `policy_engine.evaluate` → persist **exact bytes** encrypted + pending
approval (SHA-256 bound).

`execution.execute_approved_preview` → `gateway.transmit`: reload exact bytes → re-hash →
re-run policy on those bytes → `approval_service.is_valid` (hash/provider/agent/task/
mode/classification/policy-version/expiry/consumed) → read credential → `consume_once`
(atomic, before I/O) → audit → transmit → validate → broker. Any failure raises
`EgressBlockedError` and nothing is sent.
