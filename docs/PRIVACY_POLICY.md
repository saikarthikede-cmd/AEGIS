# Privacy Policy (Product Behaviour)

This is a description of how the AEGIS prototype handles data, not a legal privacy policy for a deployed service.

## Local-first commitment

- Documents, extracted text, embeddings, indexes and token mappings are processed and stored on the local machine.
- By default the backend makes no external requests. If a user turns sending on after the native confirmation, the gateway may call one of the allowlisted providers (Groq, Google Gemini, OpenRouter, OpenAI) after policy checks and a fresh signed exact-payload approval.
- No telemetry, analytics, crash reporting or remote logging exists.
- No CDN-hosted assets are loaded by the frontend.

## What is stored locally

| Data | Location | Protection |
|---|---|---|
| Workspace metadata | `%LOCALAPPDATA%\AEGIS\aegis.db` | Filesystem ACLs; no content |
| Audit metadata | same | Hash-chained; redacted payloads |
| Master key | `secrets/master.key.dpapi` | Windows DPAPI |
| API token | `secrets/api_token.dpapi` | Windows DPAPI |
| Encrypted blobs | `blobs/<workspace-id>/` | AES-256-GCM, per-workspace key |
| Dev token (dev only) | `secrets/dev_token.txt` | Plaintext; dev builds only |

## Disclosure to external providers (implemented; disabled by default)

Controlled External Mode exists and is **off by default**. When an operator explicitly enables egress:

1. Only sanitized, task-specific context may be sent.
2. Original documents never leave the machine.
3. The exact payload is displayed before transmission.
4. Transmission requires explicit approval bound to the payload hash.
5. Audit metadata records that a disclosure occurred, without storing the content.
6. Token mappings remain local and are never included (only opaque `[[AEGIS:TOKEN:…]]` placeholders may appear).

## User responsibilities

- Treat findings as untrusted until validated.
- Do not enable dev mode on shared or untrusted machines.
- Remove `%LOCALAPPDATA%\AEGIS` when decommissioning the installation.

## Limitations

AEGIS cannot guarantee that sanitized information is non-identifying, prevent inference from disclosed fragments, or protect against a compromised user session or operating system.
