# Data Flow

## 1. Implemented flow (Phase 1)

```
User action (React)
   │  fetch + X-AEGIS-Token
   ▼
FastAPI middleware: CORS → Host allowlist → size limit → headers/request ID
   │
   ▼
Route → token dependency → service
   │
   ├── SQLite: workspaces, audit_events (metadata only)
   ├── DPAPI keyring: master key, API token
   └── Blob store: AES-256-GCM ciphertext, per-workspace key
```

Data that crosses the boundary:

| Direction | Data | Notes |
|---|---|---|
| UI → backend | Workspace name/description, IDs | Validated by Pydantic; extra fields rejected |
| Backend → UI | Workspace metadata, health, error codes | No keys, no file paths, no token |
| Backend → disk | Ciphertext, DPAPI blobs, SQLite metadata | Content excluded from SQLite |
| Backend → external | **Nothing** | No provider integration exists |

## 2. Planned end-to-end flow (Phase 2–7)

```
1  Upload ───────▶ validate (type, size, hash) ──▶ encrypted original
2  Parse locally ─▶ text + page/section map ────▶ encrypted extracted text
3  Chunk ────────▶ chunks + provenance ────────▶ encrypted chunk store
4  Embed locally ─▶ vectors ───────────────────▶ local index
5  Task ─────────▶ retrieve top-k ─────────────▶ chunks with sources
6  Privacy ──────▶ findings + sanitization ────▶ sanitized context
7  Context ──────▶ per-agent packages ─────────▶ disclosure ledger update
8  Policy ───────▶ allow/deny + matched rules ─▶ decision record
9  Preview ──────▶ exact bytes + hash ─────────▶ user decision
10 Gateway ──────▶ verify hash/policy/approval ▶ HTTPS provider
11 Response ─────▶ broker ──▶ validation ──────▶ local results
12 Audit ────────▶ metadata + hashes only
```

## 3. Egress invariants (must hold at every phase)

1. Original document bytes never leave the machine.
2. Extracted full text never leaves the machine.
3. Embeddings, indexes and token mappings never leave the machine.
4. Credentials and private keys never leave, in any form.
5. Only sanitized, approved, task-scoped payloads may leave, and only via the gateway.
6. The transmitted bytes equal the approved bytes; the gateway recomputes the hash.
7. Every external request produces an audit event without raw content.

## 4. Current enforcement of invariants

- Invariants 1–6 are **structurally true today** because no egress path exists at all.
- Invariant 7 is implemented for workspace lifecycle and audit events; provider events do not exist yet.
- Strict Local Mode is recorded in settings and surfaced in the UI; the policy engine that enforces it for external calls arrives in Phase 5–6. Until then, absence of a gateway is the enforcement.

## 5. Data retention

| Data | Retention | Deletion |
|---|---|---|
| Encrypted blobs | Until workspace/document deletion | Overwrite + unlink (best effort) |
| SQLite metadata | Until workspace deletion | Soft delete for workspaces; audit retained |
| Audit events | Append-only | No deletion path in prototype |
| Dev token | Dev sessions | Remains until removed manually |
| Keys | Installation lifetime | Manual removal invalidates all data |

## 6. Locality notes

- The backend never calls the network today.
- Frontend makes exactly one class of request: loopback API calls.
- No analytics, telemetry, crash reporting or fonts fetched from CDNs.
