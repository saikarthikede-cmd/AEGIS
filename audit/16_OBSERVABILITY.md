# Phase O — Observability and Operations

## What exists
- **Structured logs:** request logs with method/path/status/duration/request-id (`main.py:111-118`). Log level configurable.
- **Log redaction:** `SecretRedactingFilter` scrubs credentials/PII from messages and tracebacks (`core/logging.py`, `test_logging.py`).
- **Audit trail:** hash-chained, metadata-only events for workspace/document/privacy/approval/provider lifecycle (`audit_engine/`).
- **Health endpoint:** `/health` with DB/keyring checks.
- **Desktop readiness probe:** authenticated HTTP probe after sidecar spawn (`lib.rs:214-250`).

## What is missing
- **No error tracking** (no Sentry/crash reporting). For a privacy-first local app this is a deliberate choice, but there is no operator-visible crash channel. **P3 accepted.**
- **No metrics** (no Prometheus/OTel). Local app; not applicable. **N/A.**
- **No alerting** to a human. Single-user local. **N/A.**
- **No dashboards/runbooks** for launch-day monitoring. **P3.**
- **No external uptime monitoring.** **N/A.**

## Findings
| ID | Severity | Item | Status |
|---|---|---|---|
| O1 | P3 | No error tracking / crash channel (deliberate for privacy) | ACCEPTED |
| O2 | P3 | No metrics/dashboards | ACCEPTED (local single-user) |
- Observability is appropriate for a local-first desktop prototype; the audit chain + structured logs are the intended operator surface.
