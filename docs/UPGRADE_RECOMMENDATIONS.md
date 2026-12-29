# AEGIS — Optimization & Upgrade Recommendations

Prepared 2026-12-08. **Historical baseline only:** recommendations below were based on the
repository state on that date and have been superseded by later v1.1/v1.2 work. In
particular, parser-worker isolation/timeouts, API rate limiting, SBOM generation,
provider support, offline name detection, D6/D7 review/restore, and the Ask UI are now
implemented. Use `IMPLEMENTATION_STATUS.md` for current status. Sources were official
docs and widely-used open-source projects, cross-checked against the then-current code.
Each item lists **evidence**, **why it mattered for AEGIS**, **cost/risk**, and a
**recommendation**.

Legend: **[VERIFIED]** = confirmed in this repo or by running it; **[EXTERNAL]** =
supported only by the linked upstream source; **[INFERRED]** = reasoned from evidence.

---

## 0. How the app is shaped today (baseline for these recommendations)

- Single-process FastAPI + SQLite (`backend/app/core/database.py`), `BEGIN IMMEDIATE`
  serializes transactions. **[VERIFIED]**
- Local retrieval: FastEmbed `BAAI/bge-small-en-v1.5` (384-dim, English) + FAISS
  `IndexIDMap2` inner-product; index is **rebuilt per workspace** and marked stale on
  any document change (`backend/app/local_intelligence/service.py`). **[VERIFIED]**
- Chunk token budgeting uses a fixed `CHARS_PER_TOKEN = 4` estimate
  (`backend/app/document_engine/chunker.py:30`). **[VERIFIED]**
- Parsers (PDF/DOCX/TXT) run **in-process** with format/size limits but no worker
  isolation or hard timeout (`backend/app/document_engine/service.py:189`). **[VERIFIED]**
- Privacy detection is regex + validators + entropy
  (`backend/app/privacy_engine/detectors.py`). **[VERIFIED]**
- Provider egress: single gateway, dormant by default. **[VERIFIED]**
- No rate limiting anywhere (`grep` for rate/throttle → none). **[VERIFIED]**
- No SBOM, no dependency-update bot, no OpenTelemetry. CI runs on `windows-latest`
  with ruff + pytest + coverage gate + pip-audit + npm audit + Playwright + cargo check
  (`.github/workflows/ci.yml`). **[VERIFIED]**
- Tauri capabilities are minimal (`core:default` only). **[VERIFIED]**

---

## Tier 1 — High impact, low risk (do these first)

### 1.1 Adopt `uv` for reproducible, fast Python installs and a portable lock
- **External:** uv is a Rust-based package/project manager with a universal `uv.lock`
  and `uv sync --locked`; 10–100x faster than pip. It can export SBOMs (CycloneDX).
  [astral-sh/uv](https://github.com/astral-sh/uv)
- **Why AEGIS:** setup/build is pip-based with a hand-generated `requirements.lock`
  (`pyproject.toml:9-11`); builds and CI installs are slow and the lock is a `pip freeze`.
- **Cost/risk:** Low. Keep `pyproject.toml`; add `uv.lock`, `uv sync --locked`, and
  optionally `uv export --format cyclonedx1.5` for an SBOM.
- **Recommendation:** Adopt. Use `--locked` in CI and in `scripts/setup.ps1`.

### 1.2 Real tokenizer for chunk/context budgeting
- **Repo:** `chunker.py:30` uses `CHARS_PER_TOKEN = 4`; `local_intelligence/context.py`
  already calls `embedder.count_tokens(...)` where available. **[VERIFIED]**
- **External:** The FastEmbed provider already exposes `token_count`
  (`backend/app/local_intelligence/embeddings.py:56-59`). **[VERIFIED]**
- **Why:** the estimate is conservative but uneven across scripts/languages; the context
  budget is a disclosure-control input, so accuracy matters.
- **Cost/risk:** Low. `estimate_tokens` is used only for chunk metadata and packing;
  swap to the real tokenizer where a provider is available, keep the estimate as a
  fallback for the pure-function chunker.
- **Recommendation:** Add a tokenizer-backed estimate path; keep the deterministic
  fallback for tests.

### 1.3 Bump the embedding model / add multilingual option
- **Repo:** English-only `bge-small-en-v1.5` (384-dim). **[VERIFIED]**
- **External:** `BAAI/bge-m3` is multilingual, 8192-token context, and supports
  dense+sparse+multi-vector; `bge-large-en-v1.5` is 1024-dim English.
  [BAAI/bge-m3](https://huggingface.co/BAAI/bge-m3)
- **Why:** the repo documents "English-only" as a known limitation; multilingual orgs
  will get poor recall.
- **Cost/risk:** Medium. Larger model = more RAM/CPU and a bigger explicit download;
  changing dimension invalidates existing indexes (they already fail closed and rebuild).
- **Recommendation:** Make the model configurable (it already is: `embedding_model`)
  and document `bge-m3` as the multilingual option; keep `bge-small` as the default.

### 1.4 Cross-encoder reranking (retrieve wide, rerank narrow)
- **External:** Reranking is described as "one of the highest-impact quality
  improvements for a RAG pipeline"; retrieve top-20, rerank to top-3–5, runs locally on
  CPU with a small cross-encoder. [LlamaIndex rerankers](https://github.com/run-llama/llama_index/blob/main/docs/src/content/docs/framework/module_guides/models/rerankers.md),
  [LangChain cross-encoder](https://docs.langchain.com/oss/python/integrations/document_transformers/cross_encoder_reranker)
  Model options: `BAAI/bge-reranker-v2-m3` (multilingual, Apache-2.0) or
  `cross-encoder/ms-marco-MiniLM-L6-v2` (tiny, English). [bge-reranker-v2-m3](https://huggingface.co/BAAI/bge-reranker-v2-m3)
- **Why AEGIS:** `search_workspace` returns raw inner-product order and feeds
  `assemble_context` directly (`local_intelligence/service.py:232`, `context.py`). The
  repo lists "no reranking" as a known limitation.
- **Cost/risk:** Low–medium. Adds a second model and CPU inference per query; keep it
  opt-in and bounded to the top-k candidates.
- **Recommendation:** Add an optional reranker stage between search and context
  assembly; measure recall@k before/after (see 3.2).

### 1.5 Enforce and check WAL maintenance + `PRAGMA optimize`
- **Repo:** WAL is set but there is no explicit checkpoint/`optimize`
  (`core/database.py:55`). **[VERIFIED]**
- **External:** SQLite docs describe automatic checkpoints and `PRAGMA optimize`.
  [SQLite WAL](https://sqlite.org/wal.html), [PRAGMA](https://www.sqlite.org/pragma.html)
- **Why:** long-lived WAL files grow; `optimize` keeps the query planner statistics fresh.
- **Cost/risk:** Very low. Run `PRAGMA optimize` on shutdown and a passive checkpoint on
  a timer.
- **Recommendation:** Add to the lifecycle shutdown and a light periodic task.

### 1.6 Dependency-update automation + SBOM in CI
- **Repo:** pinned deps, but no Renovate/Dependabot; no SBOM. **[VERIFIED]**
- **External:** OpenSSF Scorecard's `Dependency-Update-Tool` and `SBOM` checks.
  [ossf/scorecard](https://github.com/ossf/scorecard); GitHub
  [dependency-review-action](https://github.com/marketplace/actions/dependency-review).
- **Why:** supply-chain is OWASP Top 10:2025 **A03 Software Supply Chain Failures**
  (new). [OWASP Top 10:2025](https://top10.owasp.org/2025)
- **Cost/risk:** Low.
- **Recommendation:** Add Dependabot/Renovate for pip/npm/cargo; generate a CycloneDX
  SBOM as a release artifact (uv can emit it).

---

## Tier 2 — High impact, medium effort

### 2.1 Incremental index updates (stop full rebuilds)
- **Repo:** `build_workspace_index` re-embeds every chunk; any add/edit marks the
  index stale and search returns `409` until a full rebuild
  (`local_intelligence/service.py:31-140`, `search_workspace:219-229`). **[VERIFIED]**
- **External:** FAISS supports `add_with_ids`/`remove_ids`; typical RAG stacks upsert.
  [FAISS wiki](https://github.com/facebookresearch/faiss/wiki)
- **Why:** O(all chunks) rebuild per document change does not hold at 10x/100x corpus.
- **Cost/risk:** Medium. The current single-blob "atomic commit" framing
  (`service.py:126-132`) is a correctness win; incremental updates need care to keep
  crash-safety (append-only generation + periodic compaction).
- **Recommendation:** Add incremental add/remove with a generation-stamped manifest;
  keep the current full rebuild as the compaction path.

### 2.2 Isolated parser worker with a hard timeout
- **Repo:** parsing is in-process; `KNOWN_LIMITATIONS.md` and THREAT_MODEL T1/T11 call
  this out. **[VERIFIED]**
- **External:** Mature extraction stacks isolate this; e.g. Docling supports local
  execution and OCR and is designed for untrusted documents.
  [docling-project/docling](https://github.com/docling-project/docling)
- **Why:** a hostile PDF/DOCX can still burn CPU/memory in the API process (OWASP
  A10:2025 Mishandling of Exceptional Conditions).
- **Cost/risk:** Medium. A `multiprocessing`/subprocess worker with a wall-clock timeout
  and a memory cap, plus a queue depth limit.
- **Recommendation:** Move `parse_document` to a bounded worker pool with a hard timeout
  and a fail-closed error code.

### 2.3 Rate limiting / concurrency caps on the local API
- **Repo:** none. **[VERIFIED]**
- **External:** Standard middleware patterns; OWASP recommends resource limits.
  [OWASP Top 10:2025](https://top10.owasp.org/2025)
- **Why:** even loopback-only, a stuck/looping client or a runaway parser can starve the
  single worker; uploads and index builds are the expensive paths.
- **Cost/risk:** Low–medium. Simple token-bucket/semaphore per route class; return `429`.
- **Recommendation:** Add a concurrency semaphore for upload/parse/index and a per-token
  rate limit; document that it is defense-in-depth, not a security boundary.

### 2.4 OpenTelemetry (traces + metrics), local-first
- **Repo:** structured logs + request timing exist (`core/logging.py`, `main.py`);
  no traces/metrics. **[VERIFIED]**
- **External:** OTel Python auto-instruments FastAPI; can export to console/OTLP.
  [OpenTelemetry Python](https://opentelemetry.io/docs/languages/python/getting-started/)
- **Why:** SLOs need p50/p95/p99 and error rates; the middleware already logs duration
  but nothing aggregates it.
- **Cost/risk:** Low. Instrument FastAPI + httpx + SQLAlchemy; default to console/off,
  opt-in OTLP endpoint so it stays local-first.
- **Recommendation:** Add OTel with a disabled-by-default exporter and a small metrics
  endpoint; map alerts to the SLOs in 3.1.

### 2.5 OCR for scanned PDFs (optional, isolated)
- **Repo:** image-only PDFs extract empty text by design. **[VERIFIED]**
- **External:** Docling supports OCR engines (Tesseract/EasyOCR/RapidOCR) locally.
  [docling OCR](https://github.com/docling-project/docling/blob/main/docs/getting_started/installation.md)
- **Why:** scanned documents are common; empty extraction is a silent quality gap.
- **Cost/risk:** Medium. OCR is CPU-heavy → must run in the isolated worker from 2.2.
- **Recommendation:** Add OCR as an opt-in, worker-isolated step; report "no text
  extracted" honestly when OCR is off.

---

## Tier 3 — Correctness & measurement (enablers)

### 3.1 Define SLOs and map alerts to them
- **External:** OWASP A09:2025 "Security Logging & Alerting Failures" — logging without
  alerting has minimal value. [OWASP Top 10:2025](https://top10.owasp.org/2025)
- **Recommendation:** Define p95 targets for search/preview and a chain-integrity alert;
  wire to the OTel metrics from 2.4.

### 3.2 Retrieval-quality benchmark (recall@k / MRR)
- **Repo:** none; documented as a gap. **[VERIFIED]**
- **External:** MTEB/BEIR-style labelled evaluation is the standard. [BAAI/bge-m3](https://huggingface.co/BAAI/bge-m3)
- **Why:** without it, the reranker (1.4) and model change (1.3) are unmeasurable.
- **Recommendation:** Build a small labelled Q/A set per synthetic corpus and gate
  retrieval changes on recall@k.

### 3.3 Privacy-detector corpus + adversarial expansion
- **Repo:** detection precision/recall measured only on a small built-in corpus.
  **[VERIFIED]**
- **External:** Presidio is a mature alternative/addition for recognizers and
  anonymization operators. [microsoft/presidio](https://github.com/microsoft/presidio)
- **Why:** detection completeness is a core claim; a larger labelled corpus reduces
  regression risk (the review already found and fixed ReDoS in two patterns).
- **Recommendation:** Expand the labelled corpus; consider Presidio recognizers as an
  optional detector backend behind the existing `detect()` interface.

### 3.4 Fuzz the untrusted boundaries
- **Repo:** DOCX/PDF validation has targeted fixtures but no fuzzing. **[VERIFIED]**
- **External:** OSS-Fuzz / `atheris` for Python; OWASP ASVS for verification levels.
  [OWASP ASVS](https://github.com/OWASP/www-project-application-security-verification-standard)
- **Recommendation:** Add a `hypothesis`/`atheris` target for `validate_upload` and the
  parsers; run in CI on a schedule.

---

## Tier 4 — Nice-to-have / evaluate later

- **`sqlite-vec` as an embedded vector option.** Pure-C SQLite extension, runs anywhere,
  supports float/int8/bit vectors. Could replace FAISS if you want vectors co-located
  with metadata (simpler backups). Pre-v1, so evaluate carefully.
  [asg017/sqlite-vec](https://github.com/asg017/sqlite-vec)
- **`pgvector` if AEGIS ever moves off single-user SQLite.** HNSW/IVFFlat indexes.
  [pgvector](https://github.com/pgvector/pgvector)
- **Guardrails/response-validation expansion.** `guardrails-ai` offers validator
  libraries and on-fail actions; AEGIS already has a bespoke validator, so this is only
  worth it if you need a catalog of validators. [guardrails-ai/guardrails](https://github.com/guardrails-ai/guardrails)
- **Secret-scanning in CI.** `trufflehog` can scan git history/filesystem with
  verification; useful to prevent committing real keys. [trufflesecurity/trufflehog](https://github.com/trufflesecurity/trufflehog)
- **`py-spy` for production-safe profiling.** Sampling profiler, no code changes; useful
  for the isolated-parser and index-build paths. [benfred/py-spy](https://github.com/benfred/py-spy)
- **OpenSSF Scorecard GitHub Action.** Automated supply-chain health checks.
  [ossf/scorecard](https://github.com/ossf/scorecard)
- **Pydantic performance tips.** Use `model_validate_json` over `model_validate(json.loads)`
  and instantiate `TypeAdapter` once. Minor here, but relevant if request volume grows.
  [Pydantic performance](https://docs.pydantic.dev/latest/concepts/performance)
- **httpx fine-grained timeouts.** The Groq adapter already sets a timeout; consider
  explicit `httpx.Timeout(connect=, read=, write=, pool=)` for clarity.
  [httpx timeouts](https://github.com/encode/httpx/blob/master/docs/advanced/timeouts.md)

---

## What is already good (do not regress)

- Encrypted blob store with per-workspace HKDF keys + AAD binding. **[VERIFIED]**
- DPAPI key custody, fail-closed startup, tamper-evident audit hash chain. **[VERIFIED]**
- Deterministic default-deny policy + exact-bytes approval binding + dormant egress.
  **[VERIFIED]**
- Tauri capabilities kept minimal (`core:default`). **[VERIFIED]**
- CI already gates coverage, pip-audit, npm audit, Playwright+axe, cargo check.
  **[VERIFIED]**

---

## Suggested sequence

1. Tier 1.1, 1.5, 1.6 (tooling + DB maintenance) — days.
2. Tier 1.2, 1.3, 1.4 + 3.2 (retrieval quality, measured) — 1–2 weeks.
3. Tier 2.1, 2.2, 2.3 (scale + safety) — 2–4 weeks.
4. Tier 2.4, 3.1 (observability + SLOs), then 2.5/3.3/3.4.

Each change should be gated on the full suite plus the coverage gate, with
before/after measurements recorded (the review board's standing rule).
