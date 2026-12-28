import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";

import { Badge, Card, EmptyState, ErrorBanner, PageHeader, Spinner } from "../components/ui";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { highlightReview } from "../lib/highlightReview";
import { denialGuidance, EXECUTION_TIMEOUT_MESSAGE } from "../lib/approvalMessages";
import { classificationLabel, modeLabel } from "../lib/format";
import { ApiError, apiRequest } from "../services/api";
import { uploadDocument, parseDocument, listDocuments } from "../services/documents";
import { buildIndex } from "../services/intelligence";
import {
  approveExactPreview,
  createApprovalPreview,
  executeApprovedPreview,
  registerTauriApprovalKey,
  rejectPreview,
  revealToken,
} from "../services/approvals";
import type { ApprovalPreview } from "../services/approvals";
import { getBrokeredResult } from "../services/history";
import type { BrokeredResult } from "../services/history";
import { getEgressStatus } from "../services/egress";
import { listProviders } from "../services/providers";
import type { ProviderInfo } from "../services/providers";
import type { DocumentSummary, Workspace, WorkspaceList } from "../types/api";

const inputClass =
  "w-full rounded-lg border border-edge bg-surface-950 px-3 py-2 text-sm text-slate-200 outline-none focus:border-accent-500/60";

const AGENTS = [
  { value: "architecture_analysis", label: "Architecture & Technical Analysis" },
  { value: "security_analysis", label: "Security Analysis" },
] as const;

type Agent = (typeof AGENTS)[number]["value"];

export function AskPage() {
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [workspaceId, setWorkspaceId] = useState("");
  const [newWorkspaceName, setNewWorkspaceName] = useState("");
  const [providers, setProviders] = useState<ProviderInfo[]>([]);
  const [providerName, setProviderName] = useState("groq");
  const [egressEnabled, setEgressEnabled] = useState<boolean | null>(null);
  const [documents, setDocuments] = useState<DocumentSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);

  const [query, setQuery] = useState("");
  const [task, setTask] = useState("architecture and security review");
  const [agent, setAgent] = useState<Agent>("architecture_analysis");
  const [destination, setDestination] = useState<"stay" | "review">("stay");
  const [pendingDestination, setPendingDestination] = useState<"review" | null>(null);

  const [preview, setPreview] = useState<ApprovalPreview | null>(null);
  const [stage, setStage] = useState<"pending" | "approved" | "sending" | "attempted">("pending");
  const [previewErrorCode, setPreviewErrorCode] = useState<string | null>(null);
  const [result, setResult] = useState<BrokeredResult | null>(null);
  const [selectedText, setSelectedText] = useState("");
  const [unmaskIds, setUnmaskIds] = useState<string[]>([]);
  const [revealed, setRevealed] = useState<Record<string, string>>({});
  const [showExactBytes, setShowExactBytes] = useState(false);
  const [resultShowMasked, setResultShowMasked] = useState(false);

  const activeWorkspace = workspaces.find((item) => item.id === workspaceId) ?? null;
  const guidance = denialGuidance(previewErrorCode ?? preview?.policy?.reason);

  const loadDocuments = useCallback(async (id: string) => {
    if (!id) {
      setDocuments([]);
      return;
    }
    try {
      setDocuments((await listDocuments(id)).items);
    } catch {
      setDocuments([]);
    }
  }, []);

  const reload = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [workspaceResult, providerList, egress] = await Promise.all([
        apiRequest<WorkspaceList>("/workspaces"),
        listProviders(),
        getEgressStatus(),
      ]);
      setWorkspaces(workspaceResult.items);
      setProviders(providerList.items);
      setEgressEnabled(egress.enabled);
      setProviderName((current) =>
        providerList.items.some((item) => item.name === current)
          ? current
          : providerList.items[0]?.name ?? "groq",
      );
      const nextId = workspaceResult.items.some((item) => item.id === workspaceId)
        ? workspaceId
        : workspaceResult.items[0]?.id || "";
      setWorkspaceId(nextId);
      await loadDocuments(nextId);
      // Register the per-process Tauri approval key; the private key stays in Rust.
      try {
        await registerTauriApprovalKey();
      } catch {
        // Browser-only development can review a preview but cannot approve.
      }
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not load Ask data.");
    } finally {
      setLoading(false);
    }
  }, [loadDocuments, workspaceId]);

  useEffect(() => {
    void reload();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function resetReview() {
    setPreview(null);
    setStage("pending");
    setResult(null);
    setPreviewErrorCode(null);
    setSelectedText("");
    setRevealed({});
    setShowExactBytes(false);
    setResultShowMasked(false);
  }

  async function selectWorkspace(id: string) {
    setWorkspaceId(id);
    resetReview();
    setError(null);
    await loadDocuments(id);
  }

  async function createWorkspace() {
    const name = newWorkspaceName.trim();
    if (!name) return;
    setBusy(true);
    setError(null);
    try {
      const created = await apiRequest<Workspace>("/workspaces", {
        method: "POST",
        body: JSON.stringify({ name, mode: "strict_local", classification: "protected" }),
      });
      setWorkspaces((current) => [created, ...current]);
      setNewWorkspaceName("");
      await selectWorkspace(created.id);
      setNotice(`Created “${created.name}” (Local only · Protected).`);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not create the workspace.");
    } finally {
      setBusy(false);
    }
  }

  async function addFiles(files: FileList | null) {
    const file = files?.[0];
    if (!file || !workspaceId) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    resetReview();
    try {
      const uploaded = await uploadDocument(workspaceId, file);
      setNotice(`Uploaded “${file.name}”. Parsing and indexing locally…`);
      await loadDocuments(workspaceId);
      const parsed = await parseDocument(workspaceId, uploaded.id);
      if (parsed.status !== "parsed") {
        setError(`Parsing failed for “${parsed.original_filename}” (${parsed.error_code ?? "unknown"}).`);
        return;
      }
      await loadDocuments(workspaceId);
      try {
        const build = await buildIndex(workspaceId);
        setNotice(`Ready: “${parsed.original_filename}” parsed and indexed (${build.chunk_count} chunks).`);
      } catch (cause) {
        setError(
          cause instanceof Error
            ? `Parsed, but indexing failed: ${cause.message}`
            : "Parsed, but indexing failed.",
        );
      }
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Upload failed.");
    } finally {
      if (fileInput.current) fileInput.current.value = "";
      setBusy(false);
    }
  }

  function chooseDestination(next: "stay" | "review") {
    if (next === "review") {
      // Loosening the workspace to controlled external / internal needs explicit
      // confirmation, exactly like the Workspaces screen.
      setPendingDestination("review");
      return;
    }
    setDestination("stay");
    resetReview();
  }

  async function confirmDestination() {
    setPendingDestination(null);
    if (!workspaceId) return;
    setBusy(true);
    setError(null);
    try {
      const updated = await apiRequest<Workspace>(`/workspaces/${workspaceId}`, {
        method: "PATCH",
        body: JSON.stringify({ mode: "controlled_external", classification: "internal" }),
      });
      setWorkspaces((current) =>
        current.map((item) => (item.id === updated.id ? updated : item)),
      );
      setDestination("review");
      resetReview();
      setNotice("This workspace now allows AI review of this content. Every send still needs your approval.");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not change the destination.");
    } finally {
      setBusy(false);
    }
  }

  async function buildPreview() {
    if (!workspaceId || !query.trim() || !task.trim()) return;
    setBusy(true);
    resetReview();
    try {
      const created = await createApprovalPreview({
        workspace_id: workspaceId,
        query: query.trim(),
        provider: providerName,
        agent,
        task: task.trim(),
        limit: 8,
        max_tokens: 2048,
        completion_tokens: 4096,
        unmask: unmaskIds,
      });
      setPreview(created);
    } catch (cause) {
      if (cause instanceof ApiError) setPreviewErrorCode(cause.code);
      setError(cause instanceof Error ? cause.message : "Could not build a preview.");
    } finally {
      setBusy(false);
    }
  }

  async function hideSelection() {
    const term = selectedText.trim();
    if (term.length < 2 || term.length > 200) {
      setError("Select between 2 and 200 characters to hide.");
      return;
    }
    setError(null);
    setBusy(true);
    try {
      const updated = await createApprovalPreview({
        workspace_id: workspaceId,
        query: query.trim(),
        provider: providerName,
        agent,
        task: task.trim(),
        limit: 8,
        max_tokens: 2048,
        completion_tokens: 4096,
        extra_masks: [term],
        unmask: unmaskIds,
      });
      if (updated.unmatched_masks.includes(term)) {
        setError(
          "That text was not found in the question or the sources, so nothing was hidden. Select text from the message above.",
        );
        return;
      }
      setPreview(updated);
      setSelectedText("");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not hide the selection.");
    } finally {
      setBusy(false);
    }
  }

  async function setItemUnmasked(itemId: string, checked: boolean) {
    const next = checked
      ? [...new Set([...unmaskIds, itemId])].slice(0, 200)
      : unmaskIds.filter((value) => value !== itemId);
    setUnmaskIds(next);
    setBusy(true);
    try {
      const updated = await createApprovalPreview({
        workspace_id: workspaceId,
        query: query.trim(),
        provider: providerName,
        agent,
        task: task.trim(),
        limit: 8,
        max_tokens: 2048,
        completion_tokens: 4096,
        unmask: next,
      });
      setPreview(updated);
      setStage("pending");
      setResult(null);
      setRevealed({});
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not rebuild the preview.");
    } finally {
      setBusy(false);
    }
  }

  async function revealItem(itemId: string) {
    try {
      const revealedValue = await revealToken(workspaceId, itemId);
      setRevealed((current) => ({ ...current, [itemId]: revealedValue.value }));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "This item cannot be revealed.");
    }
  }

  async function approve() {
    if (!preview?.approval_id) return;
    setBusy(true);
    setError(null);
    try {
      await approveExactPreview(preview);
      setStage("approved");
      setNotice(
        preview.egress_enabled
          ? "Approved for this exact payload. Sending is on; use Send only after reviewing."
          : "Approved for this exact payload. Sending is off, so no request was sent.",
      );
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Approval failed.");
    } finally {
      setBusy(false);
    }
  }

  async function send() {
    if (!preview?.approval_id || stage !== "approved") return;
    setBusy(true);
    setError(null);
    setStage("sending");
    try {
      const execution = await executeApprovedPreview(preview);
      const brokered = await getBrokeredResult(workspaceId, execution.result_id, true);
      setResult(brokered);
      setNotice(`Answer received. Validation: ${brokered.status}. Treat it as untrusted output.`);
    } catch (cause) {
      if (cause instanceof ApiError && cause.code === "timeout") {
        setError(EXECUTION_TIMEOUT_MESSAGE);
      } else {
        setError(cause instanceof Error ? cause.message : "The approved request could not be sent.");
      }
    } finally {
      setStage("attempted");
      setBusy(false);
    }
  }

  async function reject() {
    if (!preview) return;
    setBusy(true);
    try {
      await rejectPreview(preview);
      resetReview();
      setNotice("Preview rejected. No request was sent.");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Rejection failed.");
    } finally {
      setBusy(false);
    }
  }

  const canSend = destination === "review" && egressEnabled === true;
  const lastDocument = documents[documents.length - 1] ?? null;

  return (
    <div>
      <PageHeader
        title="Ask"
        subtitle="Add a document, ask a question, choose where it may go, review the exact masked payload, then approve and read the answer. Everything runs locally until you approve."
        actions={
          <button
            disabled={busy || loading}
            onClick={() => void reload()}
            className="rounded-lg border border-edge px-3 py-1.5 text-sm text-slate-300 hover:bg-surface-800 disabled:opacity-50"
          >
            Refresh
          </button>
        }
      />

      {loading ? <Spinner label="Loading workspaces, providers and sending status…" /> : null}
      {error ? <ErrorBanner message={error} /> : null}
      {guidance ? (
        <div role="note" className="mb-4 rounded-lg border border-warn-400/30 bg-warn-400/10 px-4 py-3 text-sm text-warn-200">
          <p className="font-medium">{guidance.sentence}</p>
          <p className="mt-1 text-warn-300/90">{guidance.nextStep}</p>
          {guidance.linkPath ? (
            <Link to={guidance.linkPath} className="mt-1 inline-block text-xs font-medium text-accent-400 hover:underline">
              {guidance.linkLabel ?? "Open"}
            </Link>
          ) : null}
        </div>
      ) : null}
      {notice ? (
        <div role="status" className="mb-4 rounded-lg border border-accent-500/30 bg-accent-500/10 px-4 py-3 text-sm text-accent-300">
          {notice}
        </div>
      ) : null}

      {!loading ? (
        <div className="space-y-5">
          {/* Step 1: workspace + document */}
          <Card className="p-4">
            <h2 className="text-sm font-semibold text-slate-200">1. Add a document</h2>
            <div className="mt-3 grid gap-3 md:grid-cols-2">
              <label className="block text-xs text-slate-400">
                Workspace
                <select
                  aria-label="Workspace"
                  disabled={busy}
                  value={workspaceId}
                  onChange={(event) => void selectWorkspace(event.target.value)}
                  className={`${inputClass} mt-1`}
                >
                  {workspaces.length === 0 ? <option value="">No workspaces yet</option> : null}
                  {workspaces.map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.name} · {classificationLabel(item.classification)} · {modeLabel(item.mode)}
                    </option>
                  ))}
                </select>
              </label>
              <label className="block text-xs text-slate-400">
                New workspace (starts Local only · Protected)
                <div className="mt-1 flex gap-2">
                  <input
                    aria-label="New workspace name"
                    disabled={busy}
                    value={newWorkspaceName}
                    onChange={(event) => setNewWorkspaceName(event.target.value)}
                    maxLength={120}
                    placeholder="e.g. Vendor Review"
                    className={inputClass}
                  />
                  <button
                    disabled={busy || !newWorkspaceName.trim()}
                    onClick={() => void createWorkspace()}
                    className="shrink-0 rounded-lg border border-edge px-3 py-1.5 text-xs text-slate-200 hover:bg-surface-800 disabled:opacity-50"
                  >
                    Create
                  </button>
                </div>
              </label>
            </div>

            <div
              onDragOver={(event) => {
                event.preventDefault();
                setDragging(true);
              }}
              onDragLeave={() => setDragging(false)}
              onDrop={(event) => {
                event.preventDefault();
                setDragging(false);
                void addFiles(event.dataTransfer.files);
              }}
              className={`mt-3 rounded-lg border border-dashed px-4 py-6 text-center text-sm ${
                dragging ? "border-accent-500/60 bg-accent-500/10" : "border-edge"
              }`}
            >
              <p className="text-slate-400">Drag a .pdf, .docx or .txt file here, or</p>
              <label htmlFor="ask-document-upload" className="sr-only">
                Choose a document to upload
              </label>
              <input
                id="ask-document-upload"
                ref={fileInput}
                type="file"
                accept=".pdf,.docx,.txt"
                disabled={busy || !workspaceId}
                onChange={(event) => void addFiles(event.target.files)}
                className="mt-2 w-full text-sm text-slate-300 file:mr-3 file:rounded file:border-0 file:bg-surface-800 file:px-2 file:py-1 file:text-xs file:text-slate-300"
              />
              <p className="mt-2 text-[11px] text-slate-500">
                Parsing and indexing start automatically. Type is detected from bytes.
              </p>
            </div>
            {documents.length ? (
              <p className="mt-3 border-t border-edge pt-3 text-[11px] text-slate-500">
                {documents.length} document{documents.length === 1 ? "" : "s"} in this workspace.
                {lastDocument ? ` Latest: ${lastDocument.original_filename} (${lastDocument.status}).` : ""}
              </p>
            ) : null}
          </Card>

          {/* Step 2: ask */}
          <Card className="p-4">
            <h2 className="text-sm font-semibold text-slate-200">2. Ask</h2>
            <div className="mt-3 grid gap-3 md:grid-cols-2">
              <label className="block text-xs text-slate-400 md:col-span-2">
                Question
                <textarea
                  aria-label="Question"
                  disabled={busy}
                  value={query}
                  onChange={(event) => {
                    setQuery(event.target.value);
                    resetReview();
                  }}
                  rows={3}
                  maxLength={8000}
                  placeholder="What should the reviewer analyze?"
                  className={`${inputClass} mt-1`}
                />
              </label>
              <label className="block text-xs text-slate-400">
                Reviewer
                <select
                  aria-label="Reviewer"
                  disabled={busy}
                  value={agent}
                  onChange={(event) => {
                    setAgent(event.target.value as Agent);
                    resetReview();
                  }}
                  className={`${inputClass} mt-1`}
                >
                  {AGENTS.map((item) => (
                    <option key={item.value} value={item.value}>
                      {item.label}
                    </option>
                  ))}
                </select>
              </label>
              <label className="block text-xs text-slate-400">
                Task purpose
                <input
                  aria-label="Task purpose"
                  disabled={busy}
                  value={task}
                  onChange={(event) => {
                    setTask(event.target.value);
                    resetReview();
                  }}
                  maxLength={120}
                  className={`${inputClass} mt-1`}
                />
              </label>
            </div>
          </Card>

          {/* Step 3: where may this go */}
          <Card className="p-4">
            <h2 className="text-sm font-semibold text-slate-200">3. Where may this go?</h2>
            <div className="mt-3 grid gap-2 sm:grid-cols-2">
              <button
                type="button"
                disabled={busy}
                onClick={() => chooseDestination("stay")}
                className={`rounded-lg border px-4 py-3 text-left text-sm ${
                  destination === "stay"
                    ? "border-accent-500/60 bg-accent-500/10 text-accent-300"
                    : "border-edge text-slate-300 hover:bg-surface-800"
                }`}
              >
                <span className="block font-medium">Stay on this computer</span>
                <span className="mt-1 block text-[11px] text-slate-500">
                  Local only · nothing is sent. Search and analysis happen here.
                </span>
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={() => chooseDestination("review")}
                className={`rounded-lg border px-4 py-3 text-left text-sm ${
                  destination === "review"
                    ? "border-warn-400/60 bg-warn-400/10 text-warn-300"
                    : "border-edge text-slate-300 hover:bg-surface-800"
                }`}
              >
                <span className="block font-medium">Allow AI review of this content</span>
                <span className="mt-1 block text-[11px] text-slate-500">
                  Sends the masked payload to the provider after your approval.
                </span>
              </button>
            </div>
            {activeWorkspace ? (
              <p className="mt-2 text-[11px] text-slate-500">
                Current workspace policy: {classificationLabel(activeWorkspace.classification)} ·{" "}
                {modeLabel(activeWorkspace.mode)}.
              </p>
            ) : null}
            <div className="mt-3 flex flex-wrap items-center gap-3 border-t border-edge pt-3">
              <Badge tone={egressEnabled ? "warn" : "accent"}>
                {egressEnabled === null
                  ? "Sending status unknown"
                  : egressEnabled
                    ? "Sending is on"
                    : "Sending is off — no network requests"}
              </Badge>
              {destination === "review" && egressEnabled !== true ? (
                <span className="text-xs text-warn-300">
                  Sending is off. Turn it on in{" "}
                  <Link to="/settings" className="font-medium text-accent-400 hover:underline">
                    Settings
                  </Link>{" "}
                  before you can send.
                </span>
              ) : null}
              <label className="ml-auto block text-xs text-slate-400">
                Provider
                <select
                  aria-label="Provider"
                  disabled={busy}
                  value={providerName}
                  onChange={(event) => {
                    setProviderName(event.target.value);
                    resetReview();
                  }}
                  className={`${inputClass} mt-1`}
                >
                  {providers.map((item) => (
                    <option key={item.name} value={item.name}>
                      {item.title}
                    </option>
                  ))}
                </select>
              </label>
            </div>
          </Card>

          {/* Step 4: review */}
          <Card className="p-4">
            <h2 className="text-sm font-semibold text-slate-200">4. Review before sending</h2>
            <p className="mt-1 text-xs text-slate-500">
              Building the preview runs local retrieval and masking. It never contacts the provider.
            </p>
            <button
              disabled={busy || !workspaceId || !query.trim() || !task.trim()}
              onClick={() => void buildPreview()}
              className="mt-3 rounded-lg bg-accent-500 px-3 py-1.5 text-sm font-medium text-surface-950 hover:bg-accent-400 disabled:opacity-50"
            >
              {busy ? "Working…" : "Build masked preview"}
            </button>

            {preview ? (
              <div className="mt-4 space-y-3">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <p className="font-mono text-[11px] text-slate-500">SHA-256: {preview.payload_hash}</p>
                  <Badge tone={preview.policy.allowed ? "accent" : "danger"}>
                    {preview.policy.decision}: {preview.policy.reason}
                  </Badge>
                </div>
                <div>
                  <h3 className="text-xs font-semibold text-slate-300">User message (masked)</h3>
                  <pre
                    onMouseUp={() => setSelectedText(window.getSelection()?.toString() ?? "")}
                    className="mt-1 whitespace-pre-wrap break-words rounded-lg border border-edge bg-surface-950 p-3 text-xs text-slate-200 selection:bg-accent-500/40"
                  >
                    {highlightReview(preview.review?.user_message ?? "", preview.items ?? [])}
                  </pre>
                </div>
                {selectedText ? (
                  <div className="rounded-lg border border-edge p-3">
                    <p className="text-xs text-slate-300">
                      Selected: <span className="font-mono">{selectedText.slice(0, 200)}</span>
                    </p>
                    <button
                      disabled={busy}
                      onClick={() => void hideSelection()}
                      className="mt-2 rounded-lg border border-edge px-3 py-1.5 text-xs text-slate-200 disabled:opacity-50"
                    >
                      Also hide this
                    </button>
                  </div>
                ) : null}
                {preview.items?.length ? (
                  <ul className="space-y-2">
                    {preview.items.map((item) => (
                      <li key={item.id} className="flex flex-wrap items-center justify-between gap-2 text-xs">
                        <span className="text-slate-300">
                          {item.label} · {item.category} · {item.action}
                          {item.count > 1 ? ` ×${item.count}` : ""}
                        </span>
                        <span className="flex items-center gap-3">
                          {item.can_unmask ? (
                            <>
                              <label className="flex items-center gap-1 text-slate-400">
                                <input
                                  type="checkbox"
                                  checked={unmaskIds.includes(item.id)}
                                  disabled={busy || stage !== "pending"}
                                  onChange={(event) => void setItemUnmasked(item.id, event.target.checked)}
                                />
                                Show it for this send
                              </label>
                              <button
                                type="button"
                                onClick={() => void revealItem(item.id)}
                                className="text-accent-300 hover:underline"
                              >
                                Check what this was
                              </button>
                              {revealed[item.id] ? (
                                <span role="status" className="font-mono text-warn-300">
                                  {revealed[item.id]}
                                </span>
                              ) : null}
                            </>
                          ) : (
                            <span className="text-slate-500">Secrets can never be shown</span>
                          )}
                        </span>
                      </li>
                    ))}
                  </ul>
                ) : null}
                <details
                  className="rounded-lg border border-edge"
                  open={showExactBytes}
                  onToggle={(event) => setShowExactBytes((event.currentTarget as HTMLDetailsElement).open)}
                >
                  <summary className="cursor-pointer px-3 py-2 text-xs text-slate-400">
                    Exact bytes (source of SHA-256)
                  </summary>
                  <pre className="max-h-[28rem] overflow-auto whitespace-pre-wrap break-words border-t border-edge bg-surface-950 p-4 font-mono text-xs text-slate-200">
                    {preview.payload}
                  </pre>
                </details>

                {/* Step 5: approve + send */}
                <div className="flex flex-wrap gap-2 border-t border-edge pt-3">
                  <button
                    disabled={busy || stage !== "pending" || !preview.approval_required || !preview.approval_id || !preview.challenge_b64}
                    onClick={() => void approve()}
                    className="rounded-lg bg-accent-500 px-3 py-1.5 text-sm font-medium text-surface-950 disabled:cursor-not-allowed disabled:opacity-40"
                  >
                    Approve this exact payload
                  </button>
                  <button
                    disabled={busy || stage !== "pending" || !preview.approval_id}
                    onClick={() => void reject()}
                    className="rounded-lg border border-danger-400/40 px-3 py-1.5 text-sm text-danger-300 disabled:opacity-40"
                  >
                    Reject
                  </button>
                  <button
                    disabled={busy || !canSend || stage !== "approved"}
                    onClick={() => void send()}
                    className="rounded-lg border border-warn-400/40 px-3 py-1.5 text-sm text-warn-300 disabled:cursor-not-allowed disabled:opacity-40"
                  >
                    {stage === "sending" ? "Sending…" : "Send approved request"}
                  </button>
                </div>
                {stage === "sending" ? (
                  <Spinner label="Sending approved request… Do not close AEGIS." />
                ) : null}
              </div>
            ) : (
              <p className="mt-3 text-xs text-slate-500">
                No preview yet. Choose where this may go, then build the masked preview.
              </p>
            )}
          </Card>

          {/* Step 6: answer */}
          <Card className="p-4">
            <h2 className="text-sm font-semibold text-slate-200">6. Answer</h2>
            {result ? (
              <div className="mt-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <Badge tone={result.status === "suggested" ? "warn" : "danger"}>{result.status}</Badge>
                  <Link to="/audit" className="text-xs font-medium text-accent-400 hover:underline">
                    Open the audit entry
                  </Link>
                </div>
                <p className="mt-2 text-[11px] text-slate-500">
                  Untrusted model output. Verify claims against local sources; nothing was executed.
                </p>
                {result.restored_text ? (
                  <div className="mt-2 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-accent-500/30 bg-accent-500/10 px-3 py-2">
                    <span className="text-xs text-accent-300">
                      Real values restored on this computer only · {result.restored_count ?? 0} restored ·{" "}
                      {result.unresolved_count ?? 0} unresolved
                    </span>
                    <button
                      type="button"
                      onClick={() => setResultShowMasked((current) => !current)}
                      className="text-xs text-accent-300 hover:underline"
                    >
                      {resultShowMasked ? "Show restored values" : "Show masked version"}
                    </button>
                  </div>
                ) : null}
                <pre className="mt-3 max-h-96 overflow-auto whitespace-pre-wrap break-words rounded-lg border border-edge bg-surface-950 p-4 font-mono text-xs text-slate-200">
                  {result.restored_text && !resultShowMasked ? result.restored_text : result.text}
                </pre>
                <p className="mt-2 text-[11px] text-slate-500">
                  Result {result.result_id} · payload {result.payload_hash}
                </p>
              </div>
            ) : (
              <EmptyState
                title="No answer yet"
                description="Approve and send a preview above to see the answer here. Nothing is sent until you approve."
              />
            )}
          </Card>
        </div>
      ) : null}

      <ConfirmDialog
        open={pendingDestination === "review"}
        title="Allow AI review of this content?"
        description="This changes the workspace to Controlled external / Internal, so the masked payload may be sent to the provider after your approval. Protected content is never sent. Sending must also be switched on in Settings."
        confirmLabel="Allow AI review"
        destructive
        onConfirm={() => void confirmDestination()}
        onCancel={() => setPendingDestination(null)}
      />
    </div>
  );
}
