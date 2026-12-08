# Known Limitations

This file is intentionally blunt. AEGIS is a technical prototype.

## Not implemented

1. **Document ingestion** — upload, validation, encrypted original storage and PDF/DOCX/TXT parsing with provenance are implemented. **Not** implemented: OCR for scanned/image-only PDFs. Parsing runs in a spawned child process with a hard wall-clock timeout; it is isolated from the main process, but still runs under the same user/token and has no OS-level memory/resource sandbox.
2. **Retrieval** — local chunking, embeddings and FAISS semantic search are implemented. **Not** implemented: incremental index updates (index is rebuilt per workspace), a labelled retrieval-quality benchmark (recall@k/MRR), and reranking.
3. **Privacy engine** — local deterministic detection of PII/secrets is implemented (regex + validators + entropy) with encrypted metadata-only reports, plus irreversible redaction and reversible tokenization with an encrypted workspace token map, enforced by the default-deny policy engine. **Not** implemented: an LLM-assisted detector. Detection is pattern-based and not a guarantee of completeness.
4. **Context engine** — agent scoping and context assembly exist (retrieval → sanitize → per-agent package). **Not** implemented: task decomposition or multi-step orchestration. The cumulative disclosure ledger records exact-payload hashes and cumulative UTF-8 byte totals; policy rule R11 denies a disclosure that would exceed the configured per-workspace cap.
5. **Policy engine** — a deterministic, default-deny policy engine is implemented (`policy_engine/`), with Strict Local Mode enforced and workspace classification. The gateway re-runs the same policy at send time (Phase 4). R11 enforces the cumulative disclosure byte cap (default 100,000 bytes/workspace; configure via `AEGIS_DISCLOSURE_CUMULATIVE_LIMIT_BYTES`).
6. **Provider gateway** — a single controlled gateway with exact-bytes binding and Tauri-mediated, single-use, hash-bound approvals is implemented. The cumulative disclosure ledger is metadata-only and records allowed/denied attempts; no payload content is retained. One synthetic, owner-approved live request (G4) succeeded. No sustained live-provider validation has been performed.
7. **Agents/orchestration** — two specialized agents, a result broker and response validation exist. **Not** implemented: task decomposition and multi-step orchestration.
8. **Audit UI** — the Audit Center screen is implemented: it lists metadata-only events (filter by type, paginated) and shows hash-chain integrity via read-only, token-authenticated endpoints. It does not offer remote anchoring or rollback detection.
9. **Backend packaging** — the Windows x64 PyInstaller onedir sidecar and NSIS installer have passed isolated smoke tests (health `ok`, unauthenticated route `401`, installed app uninstalled afterward). Signing and the remaining release checks are outstanding; do not treat this prototype installer as a production release.
- **Desktop UI** — all current navigation screens are implemented. Playwright route/interaction
  coverage and axe WCAG 2.1 A/AA scans pass locally on all 11 routes. Manual desktop/Tauri
  verification remains pending. Task Monitor shows persisted synchronous approved-execution
  attempts, not a live scheduler; Results lists metadata and opens encrypted brokered content.

## Security limitations of the current build

- **SQLite is not encrypted.** Only metadata is stored there by design, but this relies on future modules following the same rule.
- **DPAPI is user-bound, not hardware-bound.** Malware running as the same Windows user can request decryption.
- **Dev token is plaintext.** `dev_token.txt` exists only in dev mode; it must not be enabled in packaged builds.
- **No OS-wide egress control.** AEGIS governs only its own integrations. Users can still send data through a browser or another tool.
- **Secure deletion is best effort.** Overwrite-then-unlink does not guarantee removal on SSDs or copy-on-write filesystems.
- **Single-user model.** No multi-user authentication, RBAC or tenancy isolation beyond workspace keys.
- **Backup/restore is operator-driven, not automatic.** `aegis-backup export/restore/rotate` provide passphrase-protected encrypted export, restore, and master-key rotation (Windows-only). There is no scheduled backup, no cloud sync, and no continuous replication.
- **Dependency audit in CI is advisory for Python.** `pip-audit` runs with `continue-on-error: true`; npm audit is run locally by `scripts/test.ps1` but is not currently a CI step.
- **Audit log has no remote anchoring.** The hash chain detects edits within the database but not a full-database rollback by an administrator.
- **Content-Length only.** Bodies without a declared length are not stream-limited yet. Uploads enforce the cap on the read stream (read up to limit + 1), but a full streaming/chunked-upload guard remains for a later phase.
- **Parser worker is not an OS sandbox.** PDF/DOCX/TXT parsing runs in a spawned child process with a hard timeout. This contains ordinary parser hangs/crashes, but the worker has the same user privileges; memory is not OS-capped and a hostile native-library exploit could still act as the user.
- **Rate limiting is per-process.** The dependency-free sliding-window limiter returns 429s and bounds its in-memory key map; it is designed for a single loopback desktop app, not as an internet-edge WAF. It keys on the client peer address (not the caller-supplied token), so bogus token rotation cannot evade the cap. Defaults: 1,200 requests/minute and 300 mutations/minute per peer.
- **No OCR.** Image-only/scanned PDFs extract no text; this is reported as empty rather than fabricated.
- **Embedding model is English-only** (`bge-small-en-v1.5`). Non-English retrieval quality is not measured.
- **Index is rebuilt, not incrementally updated.** Adding/changing a document marks the workspace index stale; search fails closed (`409`) until `/intelligence/index` is called again.
- **No retrieval-quality benchmark yet.** Correctness of ranking is not yet measured against a labelled question set, so relevance is unquantified.
- **Embedding model weights are a separate, explicit download.** The first run without provisioning reports the model unavailable; AEGIS never fetches weights implicitly at runtime.
- **Detection is not exhaustive.** Pattern/validator/entropy detectors will miss secrets that do not match known formats, and can flag benign high-entropy strings. Precision/recall are measured only on a small built-in corpus; real-world rates are unknown.
- **Detection has no context understanding.** It cannot tell that a value is public, test-only, or already-rotated; human review remains required.
- **Tokenization is not anonymization.** Tokens are only as safe as the local encrypted map; if the map and key are both compromised, values are recoverable. Tokens preserve within-workspace correlation by design.
- **Token map is process-serialized, not multi-process.** Concurrent updates are locked within one backend process; running multiple backend processes against the same data directory is not supported.
- **Sanitization is regex/validator-based.** Values that evade detection are neither redacted nor tokenized.
- **External egress is disabled by default.** `AEGIS_EXTERNAL_EGRESS_ENABLED=false`; enabling it is a deliberate operator action (G4). A single owner-approved synthetic live request was made for validation (G4); the committed default remains OFF.
- **Groq free tier is rate-limited and its terms can change.** Free-tier limits apply per model/day; it is unsuitable for high-volume automation, and data is retained only for abuse/monitoring unless Zero Data Retention is set in Groq's Data Controls. AEGIS cannot make a provider's retention policy safe. The one live smoke request (G4) used synthetic content and counted against the free-tier daily allowance.
- **Reasoning models can starve the answer.** `openai/gpt-oss-20b` spends completion tokens on hidden reasoning; AEGIS bounds this with `AEGIS_GROQ_REASONING_EFFORT` (`low` by default) and a separate completion-token budget. Other reasoning models or settings may still return empty content at the budget ceiling; this is mitigated, not eliminated.
- **Approval channel is per-process.** The desktop approval key is ephemeral; a backend restart invalidates pending approvals and they must be regenerated.
- **Prompt-injection/injection checks are heuristic.** Response validation flags likely issues; it is not exhaustive.

## Design limitations (not bugs)

- Fragmentation does not guarantee confidentiality; inference and recombination remain risks.
- Sanitization cannot guarantee that residual context is non-identifying.
- An LLM may suggest sensitive content, but it is never the disclosure authority.
- Two agents agreeing is not verification.

## Out of scope for the January prototype

Enterprise identity, organization-wide policy administration, OS-wide traffic enforcement, knowledge graphs, additional providers, distributed deployment, independent certification, advanced re-identification risk analysis.
