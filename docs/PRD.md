# Product Requirements Document (PRD)

Version: 0.1 (foundation)
Status: Living document; reflects the January 2027 prototype scope.

## 1. Objectives

| ID | Objective | Acceptance signal |
|---|---|---|
| O1 | Local-first processing | Originals, extracted text, embeddings and token maps never leave the machine |
| O2 | Controlled disclosure | No project-derived egress without the gateway, policy allow and human approval |
| O3 | Context intelligence | Retrieval returns the minimum relevant, provenance-tagged chunks |
| O4 | Context isolation | Each agent receives only its assigned package |
| O5 | Deterministic security | Policy decisions are code- and rule-driven, auditable, default-deny |
| O6 | User control | Exact payload, hash and disclosure report shown before send |
| O7 | Response validation | External output never presented as verified without local evidence |
| O8 | Secure persistence | Content encrypted at rest; keys DPAPI-wrapped; metadata minimised |
| O9 | Extensibility | Parsers, embedding providers, providers and agents behind interfaces |

## 2. Operating modes

- **Strict Local Mode** (default): no external project-derived AI requests. Fails closed.
- **Controlled External Mode**: allowlisted provider + policy evaluation + exact-payload approval.

Changing payload, provider, task, agent or relevant policy invalidates approval.

## 3. Functional requirements (P0)

### FR-1 Workspace management (implemented in Phase 1)

Create, list, rename, delete workspaces; select active workspace; workspace-scoped storage and audit.

### FR-2 Document ingestion (Phase 2)

Upload PDF/DOCX/TXT (Markdown P1). Validate type/size; parse safely; preserve page/section references; compute content hash; record processing status; store original encrypted; link extracted content to source.

### FR-3 Local intelligence (Phase 3)

Clean text; identify sections; chunk; embed locally; index (FAISS initially); semantic + metadata-filtered retrieval; return provenance; enforce workspace boundaries.

### FR-4 Privacy engine (Phase 4)

Detect PII, credentials, keys, connection strings, internal IPs, org-specific identifiers via regex + Presidio + secret patterns + custom rules. Redact irreversibly where originals are unnecessary; tokenize selectively; keep mappings encrypted and local; produce per-finding reports with method and location.

### FR-5 Context engine (Phase 5)

Task-specific packages; per-agent scoping; provenance preserved; size limits; disclosure aggregation per workspace/provider/task with source contribution tracking.

### FR-6 Policy engine (Phase 5)

Deterministic, default-deny rules (see `SECURITY_DESIGN`). Outputs allow/deny, reason, matched rules, policy version, workspace, task, timestamp. No frontend/orchestrator/LLM override.

### FR-7 Approval + gateway (Phase 6)

One real provider (OpenAI-compatible: Groq/OpenRouter free tiers, xAI Grok later by base URL), credential storage via Windows credential protection, payload hashing, approval binding, exact-payload transmission, timeout/error handling, metadata-only audit.

### FR-8 Orchestration (Phase 7)

Two agents (Architecture & Technical Analysis; Security Analysis), manual selection, sub-task decomposition, agent-scoped context, execution tracking, result broker, response validation distinguishing verified / suggested / unsupported / conflicting.

### FR-9 Audit (Phase 1 foundation, expanded later)

Hash-chained metadata events for ingestion, privacy, policy, approval, request and validation. No raw secrets.

## 4. Non-functional requirements

| Area | Requirement |
|---|---|
| Platform | Windows 11 x64 desktop; Tauri 2 |
| Privacy | No telemetry; no third-party calls except approved provider gateway |
| Security | Backend-enforced auth; default-deny; fail closed; no secrets in logs |
| Performance | Parse + index a 50-page PDF in under 60 s on target hardware (Phase 2–3 target) |
| Reliability | Corrupt files rejected without crashing; partial agent failure reported |
| Maintainability | Typed Python + TypeScript; migrations; tests; ADRs |
| Accessibility | Keyboard-operable approval controls; readable contrast |

## 5. Out of scope for January 2027

Enterprise identity, multi-user RBAC, OS-wide traffic interception, distributed deployment, knowledge graphs, additional providers beyond the first adapter, independent certification.

## 6. Acceptance (Definition of Done)

The workflow below must succeed, and each negative case must be demonstrably blocked:

1. Open AEGIS, create workspace.
2. Upload PDF, DOCX, TXT.
3. Local extraction with page references.
4. Chunk + embed + index.
5. Ask technical question; retrieve relevant chunks.
6. Detect sensitive content with report.
7. Build sanitized context package.
8. Select provider and agents.
9. Policy evaluates disclosure.
10. Display exact payload + hash.
11. Approve or reject.
12. Gateway verifies approval + payload hash.
13. Transmit approved payload only.
14. Agents process assigned tasks.
15. Broker collects responses.
16. Local validation.
17. Present consolidated findings with sources.
18. Store audit metadata.

Negative cases:
- Strict Local Mode sends nothing project-derived.
- Rejected request is never transmitted.
- Altered payload cannot reuse approval.
- Restricted secrets are blocked.
- Failed policy check blocks transmission.
- Agent A cannot see Agent B's restricted context.
- No sensitive data in ordinary logs.

Current status: items 1–2 (workspace portion) and 18 (audit foundation) are implemented; the rest are scheduled. See `IMPLEMENTATION_STATUS.md`.
