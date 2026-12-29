# DECISIONS — principal-engineer review log

> Historical review log initiated 2026-12-04. Its baseline test count and coverage are
> point-in-time measurements, not current status. Current verified suite: 596 backend
> tests, 80 frontend tests; coverage 88.38% (2026-12-29, `release/v1.2`).

Legend: **VERIFIED** = I ran/read it; **INFERRED** = reasoned from evidence;
**UNKNOWN** = not established. Baseline: 236 backend tests passing, 87% coverage.

| ID | Component/Decision | Evidence | Challenges raised | Alternatives | Proof | Verdict | Iterations |
|---|---|---|---|---|---|---|---|
| D1 | Workspace-scoped AES-256-GCM blob store with HKDF per-workspace keys + AAD | `encrypted_storage/blob_store.py:40-75`, `crypto.py:35-71` | Is it correct? Can ciphertext be transplanted between workspaces? Is key derivation sound? | (a) single master key, no per-workspace derivation; (b) per-workspace random key file; (c) current HKDF+AAD | `test_blob_store.py::test_cross_workspace_copy_cannot_be_decrypted`, `test_tampered_blob_is_rejected`; `test_workspace_isolation.py` — VERIFIED pass | KEEP | 1 |
| D2 | DPAPI-wrapped master key + API token custody | `keyring.py:59-118`, `dpapi.py` | Is plaintext ever written? Fail-open on corrupt key? | (a) plaintext key file; (b) DPAPI; (c) TPM | `test_keyring.py::test_master_key_is_not_stored_in_plaintext`, `test_corrupt_master_key_fails_closed` — VERIFIED pass | KEEP | 1 |
| D3 | Deterministic default-deny policy engine (R0–R11) | `policy_engine/engine.py` | Is it fail-closed? Deterministic? Complete? | (a) LLM-judged policy; (b) rules DSL; (c) current | `test_policy_engine.py` full rule matrix, incl. R11 cumulative disclosure cap — VERIFIED pass | KEEP | 1 |
| D4 | Tauri-mediated Ed25519 approval, single-use, hash-bound | `approval_signatures.py`, `approval_service.py:188-208`, `lib.rs:54-77` | Can a local token forge approval? Replay? | (a) token-only approval; (b) auto-approve on allow; (c) signed challenge | `test_approval_api.py::test_forged_approval_signature_is_rejected`; `test_provider_gateway.py::test_gateway_transmits_once_only_with_all_controls` — VERIFIED pass | KEEP | 1 |
| D5 | **Blob-store path traversal (CWE-22) on Windows** | `blob_store.py:36-41` used `root / workspace_id` with no validation; reachable via `/intelligence/index` and `/search` because those routes never resolved the workspace | Does a crafted workspace id escape the store root? | (a) validate id charset + resolve-check; (b) hash the id to a fixed name; (c) both | **Probe** `probe_api_backslash.py`: `..%5c..%5cescape` returned **200 and wrote a `.bin` outside `blobs/`** (VERIFIED FAIL). After fix: **404**, no file created; `test_workspace_id_cannot_escape_store_root`, `test_index_route_rejects_encoded_backslash_traversal` — VERIFIED pass | **REPLACE** (fixed) | 1 |
| D6 | **Audit hash chain forks under concurrent writes** | `audit_engine/service.py` read the tail then appended within the caller's transaction; pysqlite deferred transactions let two writers read the same tail | Can two writers read the same prev_hash? Does the chain stay valid? | (a) process-global lock held to commit; (b) `BEGIN IMMEDIATE` per transaction; (c) DB-level `entry_hash` unique constraint only | **Probe** `probe_real_record_event.py` (synchronised real `record_event`): `chain_ok=False, first_bad_seq=2` (VERIFIED FAIL). Fix (b) applied: `test_concurrent_appends_preserve_a_single_hash_chain` and `probe_api_race.py` (250 concurrent creates) → `chain_ok=True` — VERIFIED pass | **REPLACE** (fixed) | 2 |
| D7 | **Quadratic detector regexes (ReDoS/DoS)** | `detectors.py` private-key lazy `BEGIN.*?END` and unbounded email/phone patterns | Does detection time scale linearly with input size? | (a) bound regex quantifiers + linear marker scan; (b) regex timeout; (c) RE2 engine | **Probe** `probe_detector_scaling.py`: 108 KB unclosed BEGIN markers **1656 ms**, 128 KB digit/hyphen **7631 ms** (VERIFIED FAIL). After fix: **31 ms** and **71 ms**, both linear; `test_detection_is_linear_on_adversarial_input` — VERIFIED pass | **REPLACE** (fixed) | 1 |
| D8 | Embedding model rebuilt + re-hashed on every request | `intelligence.py:_embedder`, `approvals.py:_get_embedder` called `verify_model_snapshot` (re-hashes ~130 MB) and constructed ONNX each call | Per-request cost at 10x? | (a) process-wide cache keyed by (dir, model); (b) module global; (c) no cache | **Probe** `probe_embedder_cache.py`: cold **149 ms** → cached **0.2 ms**; `test_get_cached_embedder_builds_once_and_reuses` — VERIFIED pass | **REPLACE** (fixed) | 1 |
| D9 | `BEGIN IMMEDIATE` for all app-managed SQLite transactions | `core/database.py` | Does it fix the fork? Does it serialize reads (cost)? | (a) global threading lock (deadlocked — rejected); (b) BEGIN IMMEDIATE; (c) deferred + unique constraint | D6 proof; full suite 247 pass — VERIFIED. **Tradeoff:** read-only transactions also take RESERVED, so concurrent readers serialize (acceptable for a single-user desktop app; documented). | KEEP | 1 |
| D10 | Local API token auth + Host allowlist + CORS | `api/dependencies.py`, `main.py:38-69,148-156` | Timing-safe? IDOR? CSRF? | (a) OS named pipe; (b) bearer token; (c) mTLS | `test_api_security.py` (401, host, CORS); IDOR probe returns 404 for cross-workspace docs/results — VERIFIED | KEEP | 1 |
| D11 | Upload validation: byte sniffing, size cap, dedupe | `document_engine/validation.py`, `documents.py:70-88` | Trust filename/content-type? Zip bombs? | (a) trust client; (b) sniff bytes; (c) AV scan | `test_document_validation.py`, `test_document_parsing.py` (DOCX ratio/entry limits) — VERIFIED | KEEP | 1 |
| D12 | Egress dormant by default; single gateway | `gateway.py`, `config.py:71`, `execution.py` | Fail-closed? Bypassable? | (a) enabled default; (b) dormant default; (c) feature flag | `test_e2e_workflow.py` step 13 (503 before network); `test_provider_gateway.py` — VERIFIED | KEEP | 1 |
| D13 | Hash-chained audit log has no remote anchoring | `KNOWN_LIMITATIONS.md:27` | Detect full-DB rollback? | (a) remote anchor; (b) local chain only; (c) append-only file | Documented residual; not implemented | ESCALATE (product decision) | 1 |
| D14 | No rate limiting on the local API | grep found none; `KNOWN_LIMITATIONS` | Loopback abuse / resource exhaustion? | (a) token-bucket middleware; (b) rely on loopback; (c) OS ACL | No control exists; loopback + token is the only barrier — INFERRED | ESCALATE (accepted residual for single-user) | 1 |
| D15 | In-process parsers, no isolated worker/OCR | `document_engine/service.py:189-194` | Hostile file CPU/memory? | (a) subprocess with timeout; (b) in-process with limits; (c) WASM | Limits enforced (pages, zip entries/ratio); no hard timeout — VERIFIED by reading; documented T1/T11 | ESCALATE (documented follow-up) | 1 |

## What was kept, replaced, escalated, and later resolved

- **Kept (proven sound):** D1–D4, D9, D10–D12. The crypto, key custody, policy,
  approval, auth, validation and dormant-egress designs are coherent and test-backed.
- **Replaced (real defects, fixed and re-tested):** D5 path traversal, D6 audit-chain
  fork, D7 detector DoS, D8 per-request model rebuild.
- **Resolved after this review's baseline:** D13 audit anchoring remains a documented
  residual (remote anchoring is still absent); D14 rate limiting was implemented; D15
  parser isolation/hard timeouts were implemented, while OCR remains out of scope.
  The original D13–D15 rows below describe their 2026-12-04 baseline assessment.


## Alternatives tables (condensed for the replaced items)

| Item | Correctness | Performance | Cost | Complexity | Security | Operability | Migration risk |
|---|---|---|---|---|---|---|---|
| D5 (a) charset+resolve check | high | n/a | none | low | high | high | none |
| D5 (b) hash id to name | high | n/a | none | low | high | med (dirs unreadable) | breaks existing dirs |
| **D5 chosen: (a)+(b) style — allowlist id, hash blob names** | high | n/a | none | low | high | high | none (existing ids are UUIDs) |
| D6 (a) global lock | med | low | none | high (deadlock) | med | low | none |
| D6 (b) BEGIN IMMEDIATE | high | med (serial reads) | none | low | high | high | none |
| **D6 chosen: (b)** | high | acceptable | none | low | high | high | none |
| D7 (a) bounded regex + scan | high | high (linear) | none | low | high | high | none |
| D7 (c) RE2 engine | high | high | new dep | med | high | med | none |
| **D7 chosen: (a)** | high | high | none | low | high | high | none |
| D8 (a) cache keyed by (dir, model) | high | high | memory | low | high | high | none |
| D8 (c) no cache (status quo) | high | poor | none | none | high | high | none |
| **D8 chosen: (a)** | high | high | small | low | high | high | none |

## v1.1 change-note decisions (2026-12-18)

The owner's v1.1 change note replaced the administrator registry switch and added
more providers. Recorded here for traceability.

| ID | Decision | Rationale | Evidence |
|---|---|---|---|
| D16 | **Sending is user-controlled in Settings, not an admin registry key.** Off by default; turned on by any user after a native Windows confirmation of a single-use, signed challenge; turning off is immediate. The choice is stored in SQLite (`app_settings`) and governs the gateway via one function (`core/app_settings.effective_egress_enabled`). | The owner decided any user may enable sending; the old `winreg`/HKLM switch is cancelled and removed. | `api/routes/egress.py`, `core/egress_control.py`, `core/app_settings.py`; `frontend/src-tauri/src/lib.rs` (registry code removed); tests in `test_egress_api.py` |
| D17 | **Multiple providers (Groq, Gemini, OpenRouter, OpenAI).** Each has a fixed host and payload shape; keys are recognised by prefix only and never probed against providers. `POLICY_VERSION` raised to `2`. | The owner wants free providers now; guessing model IDs is forbidden, so defaults are configurable per provider. | `provider_gateway/catalog.py`, `registry.py`, `openai_compatible.py`; `policy_engine/engine.py`; tests in `test_providers_api.py` |
| D18 | **Scoped temporary pip-audit exception for Pillow `CVE-2026-137940` / `GHSA-rr9w-vmjp-9cg9` at `13.0.0`.** | The advisory has no patched version (`<=13.0.0` affected; 13.0.0 is the latest available). Pillow is transitive through FastEmbed/Hugging Face Hub and pypdf; code search confirms AEGIS does not import Pillow/PIL or use `ImageMath`. Avoid a blanket ignore: only this CVE is ignored in local and CI audits. The exception expires 2027-01-31 and a test fails if Pillow changes from 13.0.0 or the deadline passes. | `scripts/test.ps1`, `.github/workflows/ci.yml`, `backend/tests/unit/test_dependency_audit_exception.py`; manual `pip-audit --ignore-vuln CVE-2026-137940` exit 0 — VERIFIED |
| D19 | **Offline person-name detection via Presidio + one bundled spaCy model (v1.2 D4.1).** A registry with *only* the spaCy recognizer is built and only `PERSON` is requested, so Presidio's URL/e-mail recognizers (and the `tldextract` network path) are never loaded. Owner selected `en_core_web_md` 3.8.0. The model is copied into a SHA-256-verified snapshot at build time; missing, unset or tampered model raises and the API returns plain 503 `name_detection_unavailable`. The public-source Indian lexicon has 17,644 tokens, derived from three sampled CC BY 4.0 NVIDIA Nemotron-Personas-India `en_IN` shards across all 36 states/UTs (provenance in `docs/NAME_LIST_SOURCE.md`); a stoplist and pair guard cut false alarms (D22). Visible corpus: 63/69 person values. This is not held out; the reviewer’s unseen score was below target. | Owner model choice: md. Packaged sidecar folder 453.77 MiB, measured peak RSS 436.6 MiB, launch-to-first-scan 6.65 s; socket-blocked sidecar name test passes. Dependencies `presidio-analyzer==2.2.366`, `spacy==3.8.21`, md wheel URL+SHA-256; NumPy lock 2.4.6. | `privacy_engine/names.py`, `name_model.py`, `data/indian_names.txt`; D6/D7 tests cover review, unmask, reveal and restore — VERIFIED |

Consequence: with user-controlled egress there is no company-wide lock yet; a user of
the same Windows account can switch sending on. A company lock is planned for v3.0
(recorded in `KNOWN_LIMITATIONS.md`).

## v1.2 review decisions (2026-12-28)

| ID | Decision | Rationale | Evidence |
|---|---|---|---|
| D20 | **Review items are built from the merged payload masks, per body.** `_review_items` reads the sanitizer's merged replacements for the question and each source separately, so every token in the payload has exactly one item and unmasking all items removes every token. Offsets are never compared across bodies. | The old code built items from raw findings across all bodies and compared their positions, so a secret in the question could suppress an unrelated same-position name, and tokens not in the payload could be created. | `provider_gateway/preview_service.py`; `backend/tests/unit/test_preview_review.py` (every-payload-token-has-one-item, unmask-all-removes-all, question/source offset isolation, three-word name) — VERIFIED |
| D21 | **Unmatched "Hide this" selections are reported, not silently dropped.** The preview response returns `unmatched_masks` and the UI tells the user the text was not found. | "Hide this" that does nothing is confusing; the user must know the selection was not applied. | `provider_gateway/preview_service.py`, `schemas.py`; `frontend/src/pages/ApprovalPage.tsx`; `test_approval_api.py::test_unmatched_extra_mask_is_reported_without_masking` — VERIFIED |
| D22 | **The name signal is filtered against a stoplist and a pair guard.** `data/name_stoplist.txt` (common words, job titles, cities, states, place words) is subtracted from the sourced lexicon, and a capitalised pair may not begin with an ordinary sentence word. The data files are bundled by the PyInstaller spec. | The broad sampled lexicon contained common words and place names, so "The Chennai team" and "Road Number Five" were flagged. Filtering cuts false alarms without touching real given names or surnames. | `privacy_engine/names.py`, `data/name_stoplist.txt`; `packaging/aegis_backend.spec`; `test_names.py`, `test_indian_name_lexicon.py`; 48 clean office samples — VERIFIED |
| D23 | **Test-only mocked provider transport (`AEGIS_MOCK_PROVIDER`).** When set (development/test only; refused in production by a settings validator), `execution._adapter_for` uses an in-process `httpx.MockTransport` instead of the real provider, so the real backend can be exercised end to end with no network. | The build prompt requires a real-backend integration test with a mocked provider. The seam never opens a socket and cannot be enabled in a production build. | `provider_gateway/execution.py`, `config.py`, `core/lifecycle.py`; `frontend/e2e-integration/app.integration.spec.ts`; `test_config.py` — VERIFIED |
