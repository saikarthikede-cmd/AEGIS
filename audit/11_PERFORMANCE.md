# Phase J — Performance and Efficiency

Method: repo benchmark (`scripts/benchmark.py`, deterministic stub embedder so numbers
isolate AEGIS plumbing, not ONNX inference), bundle measurement, and query review.
No Lighthouse/k6 available in this environment.

## Frontend
- Bundle: `index.js` 302.94 kB (94.71 kB gzip), `index.css` 20.98 kB (4.79 kB gzip), `index.html` 0.45 kB. Single route bundle (small app). No obvious heavy libs (no lodash/moment; deps are react/react-router/@tauri-apps).
- Tree-shaking/code-split: single chunk; acceptable at this size.
- Images: none bundled beyond app icons.
- Fonts: system fonts (no external fonts → no CLS from font swap).
- Re-renders: no hot-path re-render issues found; effects use stable callbacks.
- Caching: hashed asset filenames (Vite); HTML not over-cached.
- **Core Web Vitals: NOT measured** (no Lighthouse/WebPageTest). Desktop app; no mobile profile. **UNKNOWN.**

## Backend (host-local medians, 2026-12-05, stub embedder)
| Operation | median | min | max |
|---|---:|---:|---:|
| workspace_create | 8.29 ms | 6.69 | 29.58 |
| document_upload | 12.11 ms | 11.49 | 27.71 |
| document_parse | 34.94 ms | 32.30 | 76.71 |
| privacy_sanitize | 36.05 ms | 26.63 | 38.80 |
| index_build_stub | 32.78 ms | 32.68 | 57.06 |
| semantic_search_stub | 6.73 ms | 4.88 | 8.66 |

- **p50/p95/p99 under load: NOT measured** (no k6/Locust). Single-user local; the above are per-request timings, not load tests. **UNKNOWN.**
- N+1: search resolves chunks per hit via cached `docs_by_id`/`chunks_by_doc` maps (`service.py:242-276`) — no N+1 in the hot loop.
- Indexes: `documents.sha256` indexed; `workspaces` unique active-name index; `approvals.payload_hash`/`workspace_id` indexed; audit indexes on occurred_at/event_type/workspace_id (`0001`, `0002`, `0005`). Reasonable for the hot queries.
- Connection pooling: SQLAlchemy default; SQLite single-file. `check_same_thread=False`, WAL. OK.
- Caching: process-wide embedder cache (`embeddings.py:72`) — removes per-request model rebuild (a real fix; previously ~130 ms/call). Correct invalidation (keyed by dir+model).
- Heavy work: parsing is synchronous in-request (documented; bounded by size). For a desktop app, acceptable; **P3** (isolated worker is future work).
- Payload sizes: search/context have limits; list endpoints undpaged (**P3**).
- Cost: only paid operation is the provider call, bounded by `max_completion_tokens` and single-use approval. No alerting (**P3**).

## Findings
| ID | Severity | Item | Status |
|---|---|---|---|
| J1 | P3 | No Core Web Vitals / Lighthouse budget | BACKLOG |
| J2 | P3 | No load test (p95/p99) | BACKLOG |
| J3 | P3 | List endpoints unpaginated | BACKLOG |
| J4 | P3 | In-process parsing (no worker) | ACCEPTED (documented) |
- No performance "poor" rating identified for the desktop use case.
