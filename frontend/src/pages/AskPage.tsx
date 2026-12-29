import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";

import { Badge, Card, ErrorBanner, PageHeader, Spinner } from "../components/ui";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { NameDetectionBanner } from "../components/NameDetectionBanner";
import { ReviewPanel } from "../components/ReviewPanel";
import { useReviewSession } from "../hooks/useReviewSession";
import { denialGuidance } from "../lib/approvalMessages";
import { classificationLabel, modeLabel } from "../lib/format";
import { apiRequest } from "../services/api";
import { uploadDocument, parseDocument, listDocuments } from "../services/documents";
import { buildIndex } from "../services/intelligence";
import { registerTauriApprovalKey } from "../services/approvals";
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
  const [pageError, setPageError] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);

  const [query, setQuery] = useState("");
  const [task, setTask] = useState("architecture and security review");
  const [agent, setAgent] = useState<Agent>("architecture_analysis");
  const [destination, setDestination] = useState<"stay" | "review">("stay");
  const [pendingDestination, setPendingDestination] = useState<"review" | null>(null);

  const session = useReviewSession({
    workspaceId,
    query,
    task,
    agent,
    provider: providerName,
  });
  const { preview, busy: reviewBusy, error, notice, setNotice, clearMasks } = session;
  const busyAll = busy || reviewBusy;

  const activeWorkspace = workspaces.find((item) => item.id === workspaceId) ?? null;
  const guidance = denialGuidance(session.errorCode ?? preview?.policy?.reason);

  const workspaceIdRef = useRef(workspaceId);
  useEffect(() => {
    workspaceIdRef.current = workspaceId;
  }, [workspaceId]);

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
    setPageError(null);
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
      setWorkspaceId((current) =>
        workspaceResult.items.some((item) => item.id === current)
          ? current
          : workspaceResult.items[0]?.id || "",
      );
      const nextId = workspaceResult.items.some((item) => item.id === workspaceIdRef.current)
        ? workspaceIdRef.current
        : workspaceResult.items[0]?.id || "";
      await loadDocuments(nextId);
      try {
        await registerTauriApprovalKey();
      } catch {
        // Browser-only development can review a preview but cannot approve.
      }
    } catch (cause) {
      setPageError(cause instanceof Error ? cause.message : "Could not load Ask data.");
    } finally {
      setLoading(false);
    }
  }, [loadDocuments]);

  useEffect(() => {
    void reload();
  }, [reload]);

  async function selectWorkspace(id: string) {
    setWorkspaceId(id);
    clearMasks("you changed the workspace");
    session.reset();
    setPageError(null);
    await loadDocuments(id);
  }

  async function createWorkspace() {
    const name = newWorkspaceName.trim();
    if (!name) return;
    setBusy(true);
    setPageError(null);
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
      setPageError(cause instanceof Error ? cause.message : "Could not create the workspace.");
    } finally {
      setBusy(false);
    }
  }

  async function addFiles(files: FileList | null) {
    const file = files?.[0];
    if (!file || !workspaceId) return;
    setBusy(true);
    setPageError(null);
    setNotice(null);
    clearMasks("you added a document");
    session.reset();
    try {
      const uploaded = await uploadDocument(workspaceId, file);
      setNotice(`Uploaded “${file.name}”. Parsing and indexing locally…`);
      await loadDocuments(workspaceId);
      const parsed = await parseDocument(workspaceId, uploaded.id);
      if (parsed.status !== "parsed") {
        setPageError(
          `Parsing failed for “${parsed.original_filename}” (${parsed.error_code ?? "unknown"}).`,
        );
        return;
      }
      await loadDocuments(workspaceId);
      try {
        const build = await buildIndex(workspaceId);
        setNotice(`Ready: “${parsed.original_filename}” parsed and indexed (${build.chunk_count} chunks).`);
      } catch (cause) {
        setPageError(
          cause instanceof Error
            ? `Parsed, but indexing failed: ${cause.message}`
            : "Parsed, but indexing failed.",
        );
      }
    } catch (cause) {
      setPageError(cause instanceof Error ? cause.message : "Upload failed.");
    } finally {
      if (fileInput.current) fileInput.current.value = "";
      setBusy(false);
    }
  }

  function chooseDestination(next: "stay" | "review") {
    if (next === "review") {
      setPendingDestination("review");
      return;
    }
    setDestination("stay");
    session.reset();
  }

  async function confirmDestination() {
    setPendingDestination(null);
    if (!workspaceId) return;
    setBusy(true);
    setPageError(null);
    try {
      const updated = await apiRequest<Workspace>(`/workspaces/${workspaceId}`, {
        method: "PATCH",
        body: JSON.stringify({ mode: "controlled_external", classification: "internal" }),
      });
      setWorkspaces((current) => current.map((item) => (item.id === updated.id ? updated : item)));
      setDestination("review");
      session.reset();
      setNotice("This workspace now allows AI review of this content. Every send still needs your approval.");
    } catch (cause) {
      setPageError(cause instanceof Error ? cause.message : "Could not change the destination.");
    } finally {
      setBusy(false);
    }
  }

  function changeQuestion(value: string) {
    if (session.extraMasks.length > 0) clearMasks("you changed the question");
    setQuery(value);
    session.reset();
  }

  function changeTask(value: string) {
    if (session.extraMasks.length > 0) clearMasks("you changed the task purpose");
    setTask(value);
    session.reset();
  }

  function changeAgent(value: Agent) {
    if (session.extraMasks.length > 0) clearMasks("you changed the reviewer");
    setAgent(value);
    session.reset();
  }

  function changeProvider(value: string) {
    if (session.extraMasks.length > 0) clearMasks("you changed the provider");
    setProviderName(value);
    session.reset();
  }

  const canSend = destination === "review" && egressEnabled === true;
  const sendDisabledReason =
    destination !== "review"
      ? "Choose “Allow AI review of this content” before sending."
      : egressEnabled !== true
        ? "Turn sending on in Settings before you can send."
        : undefined;
  const lastDocument = documents[documents.length - 1] ?? null;

  return (
    <div>
      <PageHeader
        title="Ask"
        subtitle="Add a document, ask a question, choose where it may go, review the exact masked payload, then approve and read the answer. Everything runs locally until you approve."
        actions={
          <button
            disabled={busyAll || loading}
            onClick={() => void reload()}
            className="rounded-lg border border-edge px-3 py-1.5 text-sm text-slate-300 hover:bg-surface-800 disabled:opacity-50"
          >
            Refresh
          </button>
        }
      />

      {loading ? <Spinner label="Loading workspaces, providers and sending status…" /> : null}
      {pageError ? <ErrorBanner message={pageError} /> : null}
      <NameDetectionBanner />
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
          <Card className="p-4">
            <h2 className="text-sm font-semibold text-slate-200">1. Add a document</h2>
            <div className="mt-3 grid gap-3 md:grid-cols-2">
              <label className="block text-xs text-slate-400">
                Workspace
                <select
                  aria-label="Workspace"
                  disabled={busyAll}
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
                    disabled={busyAll}
                    value={newWorkspaceName}
                    onChange={(event) => setNewWorkspaceName(event.target.value)}
                    maxLength={120}
                    placeholder="e.g. Vendor Review"
                    className={inputClass}
                  />
                  <button
                    disabled={busyAll || !newWorkspaceName.trim()}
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
                disabled={busyAll || !workspaceId}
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

          <Card className="p-4">
            <h2 className="text-sm font-semibold text-slate-200">2. Ask</h2>
            <div className="mt-3 grid gap-3 md:grid-cols-2">
              <label className="block text-xs text-slate-400 md:col-span-2">
                Question
                <textarea
                  aria-label="Question"
                  disabled={busyAll}
                  value={query}
                  onChange={(event) => changeQuestion(event.target.value)}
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
                  disabled={busyAll}
                  value={agent}
                  onChange={(event) => changeAgent(event.target.value as Agent)}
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
                  disabled={busyAll}
                  value={task}
                  onChange={(event) => changeTask(event.target.value)}
                  maxLength={120}
                  className={`${inputClass} mt-1`}
                />
              </label>
            </div>
          </Card>

          <Card className="p-4">
            <h2 className="text-sm font-semibold text-slate-200">3. Where may this go?</h2>
            <div className="mt-3 grid gap-2 sm:grid-cols-2">
              <button
                type="button"
                disabled={busyAll}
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
                disabled={busyAll}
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
                  disabled={busyAll}
                  value={providerName}
                  onChange={(event) => changeProvider(event.target.value)}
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

          <Card className="p-4">
            <h2 className="text-sm font-semibold text-slate-200">4. Review before sending</h2>
            <p className="mt-1 text-xs text-slate-500">
              Building the preview runs local retrieval and masking. It never contacts the provider.
            </p>
            {session.extraMasks.length ? (
              <p className="mt-2 text-[11px] text-slate-500">
                Hidden items for this preview: {session.extraMasks.length}.
              </p>
            ) : null}
            <button
              disabled={busyAll || !workspaceId || !query.trim() || !task.trim()}
              onClick={() => void session.build()}
              className="mt-3 rounded-lg bg-accent-500 px-3 py-1.5 text-sm font-medium text-surface-950 hover:bg-accent-400 disabled:opacity-50"
            >
              {reviewBusy ? "Working…" : preview ? "Rebuild masked preview" : "Build masked preview"}
            </button>

            {preview ? (
              <ReviewPanel
                session={session}
                canSend={canSend}
                sendDisabledReason={sendDisabledReason}
                answerTitle="6. Answer"
              />
            ) : (
              <p className="mt-3 text-xs text-slate-500">
                No preview yet. Choose where this may go, then build the masked preview.
              </p>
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
