# Phase H — Security (OWASP Top 10:2025 + ASVS 5.0)

Scope: single-user Windows desktop, loopback-only backend. Evidence is file:line or test
name. Tools: `pip-audit`, `npm audit --omit=dev`, ruff, manual review, secret grep.
(gitleaks/trufflehog/bandit/semgrep not installed — see "Not verified".)

## A01 Broken Access Control — OK
- Every `/api/v1` router except health has `dependencies=[Depends(require_token)]` (`api/routes/*`). Verified by `security/test_api_security.py::test_workspaces_require_a_token`, `test_missing_token_is_rejected`.
- Object-level: document/privacy/results routes resolve the workspace and scope by `workspace_id`; cross-workspace access returns 404 (`test_adversarial_suite::test_cross_workspace_idor_is_denied`).
- No SSRF surface (no URL-fetch feature). CORS: `allow_credentials=False`, explicit allowlist (`main.py:148-156`).

## A02 Security Misconfiguration — OK
- Debug/docs off in production: `docs_url/openapi_url=None` when `environment=="production"` (`main.py:130-132`).
- Security headers set (`main.py:39-45`): `X-Content-Type-Options`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Cache-Control: no-store`, CSP.
- Host header allowlist (anti DNS-rebinding) + non-loopback bind refused (`config._enforce_loopback_bind`; `test_config.py`).
- No default credentials. No directory listing (FastAPI).

## A03 Software Supply Chain — OK (minor)
- Lockfiles committed (`requirements.lock`, `package-lock.json`, `Cargo.lock`).
- `pip-audit`: no known vulnerabilities. `npm audit --omit=dev`: 0. 
- CI actions pinned to major tags (`@v4`/`@v5`), not SHAs — **P3** (recommend SHA pinning).
- No SBOM generated — **P3**.

## A04 Cryptographic Failures — OK
- AES-256-GCM with random 96-bit nonce per blob; HKDF-SHA256 per-workspace subkeys; AAD binds workspace+blob id (`crypto.py`, `blob_store.py`). Tests: `test_crypto.py`, `test_blob_store.py` (tamper, wrong key, AAD mismatch, truncation).
- Master key + API token wrapped with DPAPI (`keyring.py`, `dpapi.py`); no plaintext on disk (`test_keyring::test_master_key_is_not_stored_in_plaintext`).
- No home-rolled crypto. No secrets in the client bundle (see below).

## A05 Injection — OK
- Data access via SQLAlchemy ORM/parameterized statements throughout; no string-built SQL. The one raw SQL index (`0001_initial.py`) is static DDL.
- No `dangerouslySetInnerHTML`/`innerHTML` in the frontend (grep empty); React escapes by default.
- No shell/template/LDAP injection surface.

## A06 Insecure Design — Partial
- Default-deny policy engine, single egress path, exact-payload approval — strong design.
- **No rate limiting** on the local API (`KNOWN_LIMITATIONS`); mitigated by loopback+token, single-user. **P3 accepted.**
- Business logic is simple; no payment/coupon surface.

## A07 Authentication Failures — OK
- Per-install token compared with `hmac.compare_digest` (`dependencies.py:67`). No sessions/cookies (no CSRF surface). Dev token plaintext only in dev mode (documented).

## A08 Software/Data Integrity — OK
- No deserialization of untrusted objects (`json.loads` only). Approval bound to exact SHA-256 bytes; gateway recomputes. No auto-update component.

## A09 Logging & Alerting — Partial
- Auth failures, approvals, provider requests, deletions are audited (hash-chained, metadata only). Log redaction filter present (`core/logging.py`, `test_logging.py`).
- **No alerting/monitoring** (single-user local; no SIEM). **P3 accepted.**

## A10 Mishandling of Exceptional Conditions — OK
Covered in Phase G.

## Cross-cutting
- **Secrets scan (manual):** grep over source for `sk_live`, `AKIA…`, `ghp_…`, `-----BEGIN PRIVATE KEY-----` found matches **only in synthetic test fixtures** (`test_logging.py`, `test_privacy_detectors.py`) — no real secrets. `gitleaks`/history scan **not run** (not installed).
- **Client bundle:** no `sk_`/`secret`/`PRIVATE`/API-key patterns in built JS (grep of `frontend/dist/assets/*.js`); the token is fetched at runtime via Tauri IPC, never embedded.
- **File uploads:** type sniffed from bytes, size capped, filename sanitized, stored encrypted outside any web root (`validation.py`, `blob_store.py`).
- **Privacy:** no telemetry; PII redacted/tokenized locally before any egress; user data removable by deleting `%LOCALAPPDATA%\AEGIS`.

## Findings
| ID | Severity | Item | Status |
|---|---|---|---|
| H1 | P3 | CI actions not SHA-pinned | BACKLOG |
| H2 | P3 | No SBOM | BACKLOG |
| H3 | P3 | No API rate limiting | ACCEPTED (documented) |
| H4 | P3 | No secret-history scan in CI | BACKLOG |
- **No P0/P1/P2 security finding.**

## Not verified
- gitleaks/trufflehog full-history scan, bandit, semgrep, trivy — not installed; manual review substituted.
