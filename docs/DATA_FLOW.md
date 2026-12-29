# Data Flow

## 1. Implemented flow (Phases 0–5)

```
User action (React)
   │  fetch + X-AEGIS-Token
   ▼
FastAPI middleware: CORS → Host allowlist → size limit → headers/request ID
   │
   ▼
Route → token dependency → service
   │
   ├── SQLite: workspaces, documents, audit_events (metadata only)
   ├── DPAPI keyring: master key, API token
   ├── Blob store (AES-256-GCM, per-workspace key):
   │       original, extracted text, chunk index, vector index, privacy report
   └── Local intelligence: FastEmbed (CPU/ONNX) + FAISS — all in-process
```

Data that crosses the boundary:

| Direction | Data | Notes |
|---|---|---|
| UI → backend | Workspace name/description, IDs, document bytes, queries | Validated by Pydantic; extra fields rejected |
| Backend → UI | Workspace/document metadata, health, error codes, search hits, metadata-only privacy reports | No keys, no file paths, no token, no raw secret values |
| Backend → disk | Ciphertext, DPAPI blobs, SQLite metadata | Content excluded from SQLite |
| Backend → external | **Nothing in the current default configuration** | The only route is the gateway. An owner-approved synthetic live request was made once (G4); normal outbound traffic still requires user-enabled egress, allowlisted provider, policy approval and a Tauri-signed exact-payload approval. No routine real-data provider send has been verified by a person |

## 2. End-to-end flow

```
1  Upload ───────▶ validate (type, size, hash, dedupe) ─▶ encrypted original   [done]
2  Parse locally ─▶ text + page/section map ────────────▶ encrypted extracted  [done]
3  Chunk ────────▶ chunks + provenance ─────────────────▶ encrypted chunk store[done]
4  Embed locally ─▶ vectors ────────────────────────────▶ encrypted index      [done]
5  Retrieve ─────▶ top-k ───────────────────────────────▶ chunks with sources  [done]
6  Privacy ──────▶ detect + metadata-only report ───────▶ encrypted report     [done: detect]
                   sanitize / tokenize ─────────────────▶ sanitized context    [done]
7  Context ──────▶ per-agent packages ──────────────────▶ local source refs       [done; ledger done]
8  Policy ───────▶ allow/deny + matched rules ──────────▶ decision record          [done]
9  Preview ──────▶ exact bytes + hash ──────────────────▶ encrypted pending approval [done]
10 Gateway ──────▶ verify hash/policy/approval ─────────▶ provider HTTPS (egress OFF)   [done, dormant]
11 Response ─────▶ broker ──▶ validation ───────────────▶ encrypted local results  [implemented; live path untested]
12 Restore ───────▶ token→value for payload tokens only ─▶ response-only, never stored [done v1.2]
13 Audit ────────▶ metadata + hashes only                                      [done]
```

## 3. Egress invariants (must hold at every phase)

1. Original document bytes never leave the machine.
2. Extracted full text never leaves the machine.
3. Embeddings, indexes and the token-mapping *table* never leave the machine.
4. Credentials and private keys never leave, in any form.
5. Only sanitized, approved, task-scoped payloads may leave, and only via the gateway. Reversible PII may appear only as an opaque `[[AEGIS:TOKEN:…]]` placeholder; its mapping stays local.
6. The transmitted bytes equal the approved bytes; the gateway recomputes the hash.
7. Every external request produces an audit event without raw content.

## 4. Current enforcement of invariants

- Invariants 1–6 hold for the current default configuration because external egress defaults OFF. If G4 is explicitly enabled, the gateway restricts transmissions to sanitized exact payloads with a valid signature-bound approval; an opaque tokenized PII placeholder may be present, but its encrypted reverse mapping remains local.
- Invariant 7 is implemented for preview/approval/provider lifecycle events. One synthetic owner-approved provider request (G4) succeeded; continued live-provider behavior, provider retention settings and a human clean-PC send remain unverified.
- Strict Local Mode and default-deny policy are implemented and evaluated both for preview and immediately before any configured send.
- AEGIS does not prevent a user from sending the same data through another app or browser.

## 5. Data retention

| Data | Retention | Deletion |
|---|---|---|
| Encrypted blobs | Until workspace/document deletion | Overwrite + unlink (best effort) |
| Derived data (extracted text, chunks, vector index, privacy report) | Until document/workspace deletion | Destroyed with the document/workspace |
| SQLite metadata | Until workspace deletion | Soft delete for workspaces; audit retained |
| Audit events | Append-only | No deletion path in prototype |
| Dev token | Dev sessions | Remains until removed manually |
| Keys | Installation lifetime | Manual removal invalidates all data |

## 6. Locality notes

- In the default configuration the backend makes no external network calls. If a user explicitly enables sending and completes the required controls, the gateway may call an allowlisted provider; frontend traffic otherwise consists of loopback API calls.
- No analytics, telemetry, crash reporting or fonts fetched from CDNs.
