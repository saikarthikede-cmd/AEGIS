# Threat Model

Scope: the AEGIS desktop prototype on a single Windows 11 machine. Not in scope: enterprise identity, OS-wide network enforcement, physical attacks, supply-chain compromise beyond dependency review.

Status legend: **Mitigated**, **Partial**, **Planned**, **Accepted** (residual risk documented).

## 1. Assets

- Original documents and extracted text.
- Embeddings and indexes (reconstructive risk).
- Token mappings and encryption keys.
- Disclosure records and audit trail.
- Provider credentials.
- The policy configuration itself.

## 2. Trust boundaries

1. Webview ↔ local API (loopback + token + CORS + Host validation).
2. Backend ↔ filesystem (DPAPI key custody, encrypted blobs).
3. Backend ↔ external provider (gateway implemented; policy + approval + hash binding; dormant by default).
4. Document content ↔ model prompts (untrusted data, prompt-injection surface).
5. Agent context ↔ other agents (isolation).

## 3. Threats and treatments

| # | Threat | Surface | Impact | Mitigation | Status | Verification |
|---|---|---|---|---|---|---|
| T1 | Malicious/compromised document | Upload/parsers | Parser RCE, resource exhaustion | Type/size validation; spawned parser worker with hard timeout; no macro/script execution; decompression limits; worker is not an OS sandbox | Partial (worker + timeout implemented; OS memory/resource sandbox not implemented) | `test_parser_worker.py`, parser fixtures |
| T2 | Prompt injection in documents | Retrieved text → prompt | Agent manipulation, data exfil | Treat content as data; no security decisions by LLM; delimit/fence context; policy outside model | Implemented (P5 regression) | `security/test_prompt_injection.py` |
| T3 | Malicious external provider | Gateway | Data harvesting, false responses | Allowlist, explicit approval, minimum context, no raw originals, response untrusted | Implemented (P4); one synthetic live request passed (G4) | Provider substitution tests; `scripts/smoke_live_provider.py` |
| T4 | Manipulated AI response | Result path | Misleading findings, injected instructions | Local validation, evidence checks, provenance, never auto-execute output | Implemented (P4) | Adversarial response fixtures |
| T5 | Unauthorized local process | Local API | Workspace access | Per-install token, loopback bind, Host validation, strict CORS | Mitigated (P1) | `test_api_security.py` |
| T6 | Accidental disclosure by developer | UI/logs/audit | Secret leakage | Exact-payload preview, redaction filter, metadata-only audit, no secrets in logs | Implemented (v1.2): detection + fail-closed data files | Log-capture tests; `scripts/verify_no_raw_values.py` |
| T7 | Credential leakage | Config/logs/store | Account compromise | No credentials in `.env`/repo; DPAPI custody; log redaction; Windows Credential Manager for provider keys (write-only API) | Partial | Keyring tests; secret-in-log tests; token-not-echoed test |
| T8 | Workspace access violation | Blob store/DB | Cross-project disclosure | Per-workspace HKDF keys, AAD binding, workspace-scoped queries, deletion purge | Mitigated (P1) | `test_workspace_isolation.py`, cross-workspace copy test |
| T9 | Gateway bypass | Architecture | Unlimited egress | Gateway is the only egress path; no other HTTP client permitted in provider modules | Implemented (P4, dormant); no egress enabled | Import/dependency review + network capture |
| T10 | Reconstruction via repeated requests | Fragmentation/approval | Cumulative disclosure | Per-workspace/provider/task disclosure ledger, cumulative context tracking, fresh approval on change | Implemented (P4): exact-payload approvals + revocation + cumulative ledger (R11) | `test_disclosure_ledger.py`; anti-mosaic tests |
| T11 | Parser vulnerabilities | Native parsers | Code execution | Maintained parsers, pinned versions, isolated worker, fuzzed inputs | Partial (P2) | Fuzz/regression fixtures |
| T12 | Dependency/supply chain | pip/npm/cargo | Backdoor | Pinned versions, lockfiles, audit, minimal deps, review before upgrade | Partial | Lockfiles; `pip-audit` + `npm audit` in CI (one scoped Pillow exception) |
| T17 | Damaged/missing detector data file | Bundled data files | Silent under-masking | SHA-256 manifest; a missing/empty/changed file refuses preview and scanning (503); packaging fails if a file is absent | Implemented (v1.2) | `test_data_integrity.py`; `smoke_sidecar.ps1` |
| T13 | Incorrect policy configuration | Policy engine | Over-disclosure | Default deny, explicit rules, policy version captured, tests for every rule, approval binds policy version | Implemented (P3) | Policy unit matrix |
| T14 | Local machine compromise | OS | Full compromise | Out of scope beyond DPAPI user binding and encrypted-at-rest | Accepted | Documented |
| T15 | DNS rebinding / malicious web page | Loopback API | Unauthorized API use | Host allowlist + token + CORS | Mitigated (P1) | Host/CORS tests |
| T16 | Approval/payload mismatch | Approval UI → gateway | Sending unapproved data | Hash displayed and recomputed at gateway; approval bound to hash/provider/task/agent/policy | Implemented (P4) | Mutation-after-approval test |

## 4. Residual risks (explicit)

- DPAPI protects keys at rest for the current Windows user; malware running as that user can request decryption.
- Secure deletion on SSDs cannot be guaranteed; overwrite-then-unlink is best effort.
- Sanitization cannot guarantee that residual context is non-identifying.
- SQLite metadata is not encrypted; it is deliberately limited to identifiers and non-sensitive fields.
- Development mode writes a plaintext token for the Vite server; packaged builds use an in-memory per-launch token instead.
- OS-wide egress is not intercepted; users can still paste data into a browser.

## 5. Verification philosophy

Every mitigation must have a test that fails if the control is removed. Security tests live in `backend/tests/security` and run in the normal suite; they are not optional.
