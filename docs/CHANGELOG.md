# Changelog

All notable changes to AEGIS. Format loosely follows Keep a Changelog.

## [0.1.0] — 2026-12-03

### Added

- Repository foundation: Python package, Alembic migrations, React/Vite/Tailwind frontend, Tauri 2 shell, PowerShell dev scripts.
- FastAPI backend bound to loopback with `/api/v1/health` and workspace CRUD.
- Per-install local API token, DPAPI-wrapped, required on all non-health routes.
- Host validation (DNS-rebinding mitigation), strict CORS, request-size limit, security headers, request IDs.
- Encrypted blob storage: AES-256-GCM, HKDF per-workspace keys, AAD workspace binding, atomic writes, best-effort overwrite on delete.
- DPAPI master key custody with fail-closed behaviour on corruption.
- Tamper-evident audit event hash chain with redacted metadata payloads.
- Logging filter that redacts credentials, connection strings, emails and private IPs.
- React application shell: dashboard, workspace management, settings, honest placeholders for future modules.
- Security and integration test suite: 58 tests.

### Security notes

- Development mode writes a plaintext dev token for the Vite server; documented as dev-only.
- SQLite intentionally stores metadata only.
- No external provider integration exists; no egress path is implemented.
