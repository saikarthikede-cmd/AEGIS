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
9. **Backend packaging** — the Windows x64 PyInstaller onedir sidecar and NSIS installer have passed isolated smoke tests (health `ok`, unauthenticated route `401`, installed app uninstalled afterward). Signing and the remaining release checks are outstanding; the clean-PC test has **not yet been run by a person**; do not treat this prototype installer as a production release.
- **Desktop UI** — all current navigation screens are implemented, including the v1.2 **Ask** one-screen flow (D8: add a document, ask, choose destination, review, approve, send, read the answer). Playwright route/interaction
  coverage and axe WCAG 2.1 A/AA scans pass locally on all 12 routes. Manual desktop/Tauri
  verification remains pending. Task Monitor shows persisted synchronous approved-execution
  attempts, not a live scheduler; Results lists metadata and opens encrypted brokered content.
- **v1.2 detection is still not exhaustive.** Known gaps are postal addresses, salaries and
  money amounts, names in non-Latin scripts, other Indian IDs (passport, voter ID, driving
  licence, vehicle number) and IPv6. A perfect score on the visible sample set does not prove
  nothing will be missed; the owner's held-out set is the meaningful generalization check.

## Security limitations of the current build

- **SQLite is not encrypted.** Only metadata is stored there by design, but this relies on future modules following the same rule.
- **DPAPI is user-bound, not hardware-bound.** Malware running as the same Windows user can request decryption.
- **Dev token is plaintext.** `dev_token.txt` exists only in dev mode; it must not be enabled in packaged builds.
- **No OS-wide egress control.** AEGIS governs only its own integrations. Users can still send data through a browser or another tool.
- **Secure deletion is best effort.** Overwrite-then-unlink does not guarantee removal on SSDs or copy-on-write filesystems.
- **Single-user model.** No multi-user authentication, RBAC or tenancy isolation beyond workspace keys.
- **Backup/restore is operator-driven, not automatic.** `aegis-backup export/restore/rotate` provide passphrase-protected encrypted export, restore, and master-key rotation (Windows-only). There is no scheduled backup, no cloud sync, and no continuous replication.
- **Dependency audit runs in CI for both ecosystems.** `pip-audit` and `npm audit` are CI steps (no `continue-on-error`), and `scripts/test.ps1` runs both locally. One scoped, expiring exception applies to Pillow `CVE-2026-137940` (no patched release; see DECISIONS.md D18).
- **Audit log has no remote anchoring.** The hash chain detects edits within the database but not a full-database rollback by an administrator.
- **Content-Length only.** Bodies without a declared length are not stream-limited yet. Uploads enforce the cap on the read stream (read up to limit + 1), but a full streaming/chunked-upload guard remains for a later phase.
- **Parser worker is not an OS sandbox.** PDF/DOCX/TXT parsing runs in a spawned child process with a hard timeout. This contains ordinary parser hangs/crashes, but the worker has the same user privileges; memory is not OS-capped and a hostile native-library exploit could still act as the user.
- **Rate limiting is per-process.** The dependency-free sliding-window limiter returns 429s and bounds its in-memory key map; it is designed for a single loopback desktop app, not as an internet-edge WAF. It keys on the client peer address (not the caller-supplied token), so bogus token rotation cannot evade the cap. Defaults: 1,200 requests/minute and 300 mutations/minute per peer.
- **No OCR.** Image-only/scanned PDFs extract no text; this is reported as empty rather than fabricated.
- **Embedding model is English-only** (`bge-small-en-v1.5`). Non-English retrieval quality is not measured.
- **Index is rebuilt, not incrementally updated.** Adding/changing a document marks the workspace index stale; search fails closed (`409`) until `/intelligence/index` is called again.
- **No retrieval-quality benchmark yet.** Correctness of ranking is not yet measured against a labelled question set, so relevance is unquantified.
- **Embedding model weights are bundled in the installer.** `scripts/build_backend.ps1` provisions the pinned public snapshot into the ignored `packaging/model-cache` and hash-verifies it before packaging, so an installed app can index and search with no internet. Source checkouts still provision explicitly; AEGIS never fetches weights implicitly at runtime.
- **Sending is off by default and any user can switch it on.** The user toggles it in Settings after a native confirmation; the choice is stored locally and governs sending. This is not protection against another user of the same Windows account, and there is no company-wide lock yet.
- **v1.2 is for made-up data only.** Detection is much improved but not good enough to guarantee real confidential data is safe; the owner's clean-PC test, the native approval box and a real provider send are **not yet verified by a person**. Do not put real confidential data through this build.
- **Detection of names and Indian identifiers is implemented in v1.2.** The v1.1 build lacked this; v1.2 adds Indian identifiers (Aadhaar, PAN, GSTIN, IFSC, bank account, UPI, Indian mobile) and offline person-name detection (Presidio + bundled spaCy model, restricted to `PERSON`).
- **Detection is not exhaustive.** Pattern/validator/entropy detectors will miss secrets that do not match known formats, and can flag benign high-entropy strings. Precision/recall are measured only on a small built-in corpus; real-world rates are unknown.
- **Detection has no context understanding.** It cannot tell that a value is public, test-only, or already-rotated; human review remains required.
- **Tokenization is not anonymization.** Tokens are only as safe as the local encrypted map; if the map and key are both compromised, values are recoverable. Tokens preserve within-workspace correlation by design.
- **Token map is process-serialized, not multi-process.** Concurrent updates are locked within one backend process; running multiple backend processes against the same data directory is not supported.
- **Sanitization is regex/validator-based.** Values that evade detection are neither redacted nor tokenized.
- **Company word list is applied on this machine only.** The list masks client/project names in detection and is stored encrypted, but it is user-maintained; a name that is not on the list is not masked. Matching is whole-word and case-insensitive; it does not catch spelling variants or abbreviations.
- **Detection of person names is implemented (v1.2 D4.1) but not exhaustive.** Names use offline Presidio + bundled spaCy `en_core_web_md`, restricted to `PERSON`, plus a public-source common-name token list. The current CC BY 4.0 lexicon is derived from three sampled shards of NVIDIA Nemotron-Personas-India's synthetic `en_IN` split (17,644 tokens across all 36 states/UTs; provenance and derivation in `docs/NAME_LIST_SOURCE.md`). The lexicon is filtered against `data/name_stoplist.txt` (common English words, job titles, cities and states) and a capitalised pair may not begin with an ordinary sentence word, so "The Chennai team" is not flagged; visible person recall is unchanged at 63/69 after filtering. On the visible, overlapping made-up corpus, recall is 63/69 values. This is not a held-out estimate. Rare, novel, non-Latin and transliterated names can be missed; initials have a narrow `Dr. A. B. Surname` rule. The detector can still mislabel unusual capitalised words. Missing/unset/tampered model fails closed with a plain error. The company word list remains a manual supplement.
- **External egress is off by default and user-controlled.** Any user of the app can switch sending on in Settings after a native confirmation; the choice is stored in SQLite and governs the gateway. In development the config flag `AEGIS_EXTERNAL_EGRESS_ENABLED` applies unless `AEGIS_EGRESS_USER_CONTROLLED` is set. There is no company-wide lock (planned for v3.0), so this does not stop another user of the same Windows account.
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

## For later (not in v1.2)

Deliberately not built in v1.2. Noted here so they are not silently forgotten:

- **Code-file or repository support** as a document source.
- **Local AI models** for generation (only the local embedding model is used; generation goes through the provider gateway, which supports Groq, Google Gemini, OpenRouter and OpenAI).
- **OCR** for scanned/image-only PDFs.
- **Audit signing** (the hash chain is not cryptographically signed or remotely anchored) and **login/roles**.
- **Incremental index updates** (the index is rebuilt per workspace).
- **Other Indian IDs** (passport, voter ID, driving licence, vehicle number), postal addresses, salaries and money amounts, and IPv6 detection.
