# Product Overview

## The problem

Organizations want to use external AI services for architecture review, debugging, security assessment and documentation analysis. The documents that make those tasks useful also contain API keys, credentials, customer data, internal network details, proprietary logic and operational procedures.

Sending whole documents to an AI provider creates confidentiality, privacy and compliance exposure that most RAG tools do not govern. Retrieval reduces volume; it does not decide what is allowed to leave the machine.

## The product

AEGIS is a local-first Windows desktop application that acts as a controlled intermediary between local organizational knowledge and external AI providers.

```
ingest locally → understand locally → retrieve minimally → detect sensitive data
→ sanitize → scope per agent → decide policy deterministically
→ show exact payload → require approval → transmit → validate response
```

The defining guarantee is procedural, not magical:

> No project-derived information leaves the machine unless a deterministic policy allows the exact, displayed payload, and a human approves that exact payload.

## Who it is for

- **Security and platform engineers** reviewing internal architecture without exporting it.
- **Small engineering organizations** that need AI assistance under confidentiality constraints.
- **Consultants** handling client material that must not reach third-party models in raw form.
- **Researchers and auditors** who need a defensible record of what was disclosed.

## Operating modes

### Strict Local Mode (default)

Local parsing, indexing, retrieval and (optionally) local models only. External agent execution is disabled. If any mandatory local control cannot be enforced, the system fails closed.

### Controlled External Mode

The user selects an allowlisted provider, AEGIS builds a task-specific sanitized context package, the policy engine evaluates disclosure, the exact payload is displayed, and only explicit approval of that payload permits transmission.

## Design principles

1. **Local-first** — originals, extracted text, embeddings and token mappings stay on the machine.
2. **Backend authority** — the UI never decides whether data is safe to send.
3. **Deterministic security** — an LLM may *suggest* that something is sensitive; it may never *authorize* disclosure.
4. **Minimum necessary context** — retrieve and disclose the smallest useful scope.
5. **Context isolation** — agents receive independently scoped context, never the workspace.
6. **Exact-payload approval** — approval binds to a hash of the payload, provider, task, agent and policy version.
7. **Untrusted responses** — external output is data, not instructions, and is validated locally.
8. **Honest limitations** — no claim of absolute privacy, complete secret detection, or OS-wide enforcement.

## What AEGIS is not

- Not a chatbot and not a replacement for secure enclaves.
- Not an OS-wide firewall. The gateway governs AEGIS-managed integrations only; other applications and browsers can still send data.
- Not a guarantee that sanitized fragments cannot be recombined or inferred upon.
- Not a compliance certification.

## Success condition for the January prototype

The end-to-end workflow in `docs/PRD.md` §Acceptance must run on a Windows 11 machine: upload → extract → retrieve → sanitize → scope → policy → exact payload → approval → transmit → validate → present, with negative security tests proving rejection paths work.
