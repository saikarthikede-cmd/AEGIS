# Security Design

This document describes controls that **exist today**, then the controls the design requires later. It is not a claim of certification.

## 1. Implemented controls (Phase 1)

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

## 2. Approval and egress design (Phase 6, planned)

1. Context package is assembled from retrieved chunks.
2. Privacy engine sanitizes and produces a report.
3. Policy engine evaluates rules → decision with matched rules and policy version.
4. Payload canonicalised (stable key order) and hashed (SHA-256).
5. Approval record stores: workspace, task, provider, agent, payload hash, policy version, timestamp, user decision.
6. Gateway recomputes the hash from the exact serialized bytes, re-evaluates policy, and verifies approval is unexpired and unmatched to any prior payload.
7. Only then does the single allowlisted HTTP client transmit.
8. Any mismatch aborts locally; nothing is sent.

Approval invalidation triggers: payload byte change, provider change, task change, agent change, policy version change, expiry.

## 3. Privacy engine design (Phase 4, planned)

- Multiple detectors: regex/custom rules, Presidio recognizers, secret patterns, org-specific identifiers.
- Irreversible redaction for secrets/credentials.
- Tokenization only where correlation is needed; mappings encrypted locally and never sent.
- Detection report: category, span, line/page, detector, confidence, proposed action.
- LLM classification may *suggest*; it cannot *authorize*.

## 4. Policy engine design (Phase 5, planned)

Default deny. Rules R1–R10 from the project specification are encoded as pure functions over an explicit request model (originals present? categories present? provider allowlisted? approval present and hash-matching? mode?). Decisions are logged with policy version. No module may override.

## 5. Non-goals and honest limits

- Not OS-wide traffic enforcement.
- Not protection against a compromised user session.
- Not a guarantee of complete secret detection.
- Not protection against inference from legitimately disclosed sanitized fragments.
- Not enterprise RBAC (single-user local prototype).
