# Known Limitations

This file is intentionally blunt. AEGIS is a technical prototype.

## Not implemented

1. **Document ingestion** — no PDF/DOCX/TXT upload, parsing, OCR or extraction.
2. **Retrieval** — no chunking, embeddings, FAISS index or semantic search.
3. **Privacy engine** — no PII/secret detection, redaction or tokenization (only log redaction exists).
4. **Context engine** — no task packages, agent scoping or disclosure ledger.
5. **Policy engine** — no deterministic disclosure rules; Strict Local Mode is recorded, not yet enforced by a policy module (there is also no egress path to enforce).
6. **Provider gateway** — no external provider integration, payload hashing or approval binding.
7. **Agents/orchestration** — no agents, task decomposition, result broker or response validation.
8. **Audit UI** — audit events are recorded, but the Audit Center screen is a placeholder.
9. **Backend packaging** — the Python backend is not bundled into the installer (Phase 8).

## Security limitations of the current build

- **SQLite is not encrypted.** Only metadata is stored there by design, but this relies on future modules following the same rule.
- **DPAPI is user-bound, not hardware-bound.** Malware running as the same Windows user can request decryption.
- **Dev token is plaintext.** `dev_token.txt` exists only in dev mode; it must not be enabled in packaged builds.
- **No OS-wide egress control.** AEGIS governs only its own integrations. Users can still send data through a browser or another tool.
- **Secure deletion is best effort.** Overwrite-then-unlink does not guarantee removal on SSDs or copy-on-write filesystems.
- **Single-user model.** No multi-user authentication, RBAC or tenancy isolation beyond workspace keys.
- **No backup/restore.** No encrypted export, key rotation or recovery workflow.
- **No dependency audit in CI yet.** Lockfiles exist/are planned; automated vulnerability scanning is not wired up.
- **Audit log has no remote anchoring.** The hash chain detects edits within the database but not a full-database rollback by an administrator.
- **Content-Length only.** Bodies without a declared length are not stream-limited yet; uploads in Phase 2 must enforce streaming limits.

## Design limitations (not bugs)

- Fragmentation does not guarantee confidentiality; inference and recombination remain risks.
- Sanitization cannot guarantee that residual context is non-identifying.
- An LLM may suggest sensitive content, but it is never the disclosure authority.
- Two agents agreeing is not verification.

## Out of scope for the January prototype

Enterprise identity, organization-wide policy administration, OS-wide traffic enforcement, knowledge graphs, additional providers, distributed deployment, independent certification, advanced re-identification risk analysis.
