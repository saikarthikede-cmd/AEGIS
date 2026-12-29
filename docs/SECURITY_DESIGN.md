# Security Design

This document describes controls that **exist today**, then the controls the design requires later. It is not a claim of certification.

## 1. Implemented controls (Phase 0)

### 1.1 Local API authentication

- On first start, a 32-byte URL-safe token is generated.
- Stored at `secrets/api_token.dpapi`, wrapped with Windows DPAPI (`CryptProtectData`) using additional entropy and `CRYPTPROTECT_UI_FORBIDDEN`.
- Required on every `/api/v1` route except `/health`, via `X-AEGIS-Token` or `Authorization: Bearer`.
- Compared with `hmac.compare_digest`.
- Dev mode additionally writes `secrets/dev_token.txt` for the Vite dev server. This file is plaintext and is a documented residual risk.

### 1.2 Network surface

- Bind address defaults to `127.0.0.1`.
- `Host` header must be `127.0.0.1`, `localhost`, `::1` (plus `testserver` in tests). Others receive `400 bad_host` — DNS-rebinding mitigation.
- Startup refuses a non-loopback bind address unless `AEGIS_ALLOW_NON_LOOPBACK_BIND=1` is explicitly set (testing only, unsupported).
- CORS allowlist: Tauri origins (`tauri://localhost`, `http(s)://tauri.localhost`) plus explicit dev origins. `allow_credentials=False`.
- Request bodies whose declared `Content-Length` exceeds `AEGIS_MAX_UPLOAD_MB` are rejected with `413` before parsing.
- Security headers: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Cache-Control: no-store`, restrictive CSP on API responses.
- No wildcard CORS, no credentials, no cookies.

### 1.3 Key management

```
DPAPI(master key) ──HKDF-SHA256(info="aegis:v1:workspace:<id>")──▶ AES-256-GCM key
```

- Master key: 32 random bytes, created once, DPAPI-wrapped.
- Subkeys are purpose-bound; a key derived for one workspace cannot decrypt another.
- Blob associated data binds `blob:<workspace-id>:<blob-id>`; ciphertext moved between workspaces fails authentication.
- No key material is logged or returned by the API.
- Non-Windows hosts require an explicit `AEGIS_ALLOW_FILE_KEY=1` development fallback; otherwise startup fails.

### 1.4 Encryption at rest

- Blob envelope: `magic(2) || nonce(12) || ciphertext || tag(16)`, versioned magic authenticated as AAD.
- Each blob uses a fresh 96-bit nonce from `os.urandom`.
- Writes are atomic (`tempfile` + `fsync` + `os.replace`).
- SQLite stores metadata only, deliberately excluding document text, embeddings and token mappings.

### 1.5 Deletion

- Workspace delete soft-deletes metadata (audit continuity) and destroys encrypted blobs immediately.
- Blob delete overwrites bytes before unlink as best effort; SSD physical erasure is not guaranteed.

### 1.6 Audit integrity

- Append-only `audit_events` with `prev_hash`/`entry_hash` (SHA-256 over canonical JSON).
- `verify_chain()` detects edits or reordering.
- Payloads pass through the log redaction filter before storage.
- Audit records identifiers, hashes and counts — not raw content.

### 1.7 Log hygiene

- A logging filter redacts private keys, bearer tokens, API-key patterns, AWS keys, GitHub/Slack tokens, connection strings, password assignments, emails and private IPv4 addresses.
- Exception text is redacted and `exc_info` is detached so tracebacks cannot leak raw values.
- HTTP access logging records method, path, status, duration and request ID only.

### 1.8 Failure behaviour

- Missing/corrupt master key → startup raises; the app does not serve.
- Migration failure → startup fails.
- Database or keyring failure at runtime → `/health` returns `503 degraded`.
- Unknown workspace → `404`; duplicate name → `409`; invalid input → `422` with sanitized field errors.
- Unhandled exceptions return a generic `500` body; details go to redacted logs only.

## 2. Approval and egress design (Phase 4 — implemented, dormant)

1. Context package is assembled from retrieved chunks.
2. Privacy engine sanitizes and produces a report.
3. Policy engine evaluates rules → decision with matched rules and policy version.
4. Payload canonicalised (stable key order) and hashed (SHA-256).
5. Approval record stores: workspace, task, provider, agent, payload hash, policy version, timestamp, user decision.
6. Gateway recomputes the hash from the exact serialized bytes, re-evaluates policy, and verifies approval is unexpired and unmatched to any prior payload.
7. Only then does the single allowlisted HTTP client transmit.
8. Any mismatch aborts locally; nothing is sent.

Approval invalidation triggers: payload byte change, provider change, task change, agent change, policy version change, expiry.

## 3. Privacy engine (Phase 3 — detection implemented)

### 3.1 Implemented detection (local, deterministic, offline)

- Multiple detectors: private keys, API keys, AWS/GitHub/Slack tokens, JWTs,
  bearer tokens, connection strings, password assignments (config, code, markup,
  CLI, HTTP-header and SQL forms), emails, phones (US-style and Indian mobile),
  IPv4 (private and public), credit cards (issuer prefix + Luhn), IBANs (mod-97),
  SSNs, Indian identifiers (Aadhaar/Verhoeff, PAN, GSTIN, IFSC, bank account, UPI),
  a company word list, and high-entropy secrets (Shannon entropy + character-class
  mix).
- **v1.2 adds offline person-name detection** via Presidio + a bundled, hash-verified
  `en_core_web_md` model, restricted to the `PERSON` entity, plus a sourced
  common-name token list (see `docs/NAME_LIST_SOURCE.md`). The analyzer registry
  contains only the spaCy recognizer, so no `tldextract` network path is reachable.
  Detection is in-process with **no network and no LLM**. ADR-007 records the
  original "no Presidio" choice; v1.2 supersedes it for names only (DECISIONS D19).
- Detection fails closed: if the name model is missing, unset or tampered, preview
  and scanning are refused with a plain 503 (`name_detection_unavailable`), and the
  bundled name/stoplist/UPI data files are SHA-256 verified (a missing or changed
  file refuses too).
- Overlap suppression: overlapping findings are merged into one span masked with the
  strongest category (secret beats reversible, then the longer span); low-confidence
  detectors (phone, entropy) skip spans already claimed by stronger detectors.
- Reports are **metadata-only** (category, detector, span, line, confidence) and stored
  encrypted in the workspace blob store; raw matched values are never persisted,
  logged, or returned by the API.
- Detection quality is measured on the built-in labelled corpus and guarded by
  `backend/tests/detection/test_detection_targets.py`; the corpus is a floor, not a
  guarantee, and the owner's held-out set is the meaningful generalization check.

### 3.2 Implemented redaction & tokenization (Phase 3)

- **Secrets are irreversibly redacted** to `[REDACTED:<category>]`; the original
  value is never stored in the sanitized derivative.
- **Reversible PII** (email, phone, private IPv4) is replaced with opaque
  `[[AEGIS:TOKEN:<hash>]]` tokens that carry no category label.
- Tokens are deterministic per (workspace, category, value) via HMAC-SHA256 with a
  workspace-derived key; the `token → value` map is stored **encrypted and
  workspace-scoped**, never returned by the API and never included in any payload.
- Sanitized derivatives are stored encrypted, separate from original/extracted text;
  deleted with the document. The token map is deleted with the workspace.

### 3.3 Deterministic policy engine (Phase 3 — implemented)

- Pure, deterministic, **default-deny** rules R0–R11 over an explicit request model.
- Strict Local Mode (R1) blocks disclosure regardless of any other input.
- Workspace classification (`protected` default, `internal`, `public`); Protected
  content is never disclosed externally (R5).
- Approval must bind the exact payload hash (R9); provider/agent allowlists are
  closed sets (R6/R7).
- `POST /policies/evaluate` is a dry run — it never transmits. The Phase 4 gateway
  will re-run the same function at send time.

### 3.4 Implemented gateway & approval (Phase 4) and packaging (Phase 5)

- Provider gateway + exact-payload approval enforcement (Phase 4, dormant).
- **Disclosure ledger (R11):** cumulative disclosure accounting is implemented. Each attempt stores only payload hash/size, provider/task, policy version, decision and cumulative bytes; the gateway denies a disclosure exceeding the per-workspace cap.
- Response validation and the local result broker are implemented.
- Packaged builds run the backend as a PyInstaller sidecar launched by the Tauri
  shell with a per-launch API token held in memory (never written to disk). Secret
  egress stays off in packaged launches.

## 4. Policy engine (Phase 3 — implemented)

Default deny. Rules R0–R11 are encoded as pure functions over an explicit request model (originals present? categories present? provider allowlisted? approval present and hash-matching? mode? classification? cumulative disclosure bytes?). Decisions carry a policy version. No module may override. `POST /policies/evaluate` is a dry run; the Phase 4 gateway re-evaluates at send time.

## 5. Non-goals and honest limits

- Not OS-wide traffic enforcement.
- Not protection against a compromised user session.
- Not a guarantee of complete secret detection.
- Not protection against inference from legitimately disclosed sanitized fragments.
- Not enterprise RBAC (single-user local prototype).

## 6. Controlled external access (Phase 4 — implemented, dormant)

- **Single egress path.** `provider_gateway/gateway.py` re-runs the deterministic
  policy on the actual payload bytes, verifies a matching approval, reads the
  credential from Windows Credential Manager, then transmits the exact approved bytes.
  A single synthetic, owner-approved live request (G4) succeeded; the default remains OFF.
- **Tauri-mediated approval.** The desktop process holds an ephemeral Ed25519 key;
  the human approves the exact displayed payload, the shell signs the server
  challenge, and the backend verifies it. A bearer token alone cannot forge approval.
- **Single-use and expiring.** Approvals bind payload hash, workspace, mode,
  classification, provider, agent, task, policy version, and are consumed atomically
  before the network call. Document/workspace deletion revokes related approvals and
  destroys their encrypted preview payloads.
- **Minimum disclosure.** Outbound payloads use opaque `[Source N]` labels; filenames,
  page numbers and chunk ids remain local. Secrets are redacted; reversible PII is
  tokenized.
- **Untrusted responses.** Responses are inspected for leaked secrets and injection
  signals, stored encrypted, and never auto-executed.
- **Dormant by default.** `AEGIS_EXTERNAL_EGRESS_ENABLED=false`; the execute endpoint
  fails closed before any credential read or network I/O. Enabling egress is the G4
  boundary and is a deliberate operator action.
