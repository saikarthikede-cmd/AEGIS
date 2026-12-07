import { useCallback, useEffect, useRef, useState } from "react";
import {
  Badge,
  Card,
  EmptyState,
  ErrorBanner,
  PageHeader,
  Spinner,
} from "../components/ui";
import { Icon } from "../components/Icon";
import { ConfirmDialog } from "../components/ConfirmDialog";
import {
  deleteDocument,
  getChunks,
  getExtractedContent,
  listDocuments,
  parseDocument,
  uploadDocument,
} from "../services/documents";
import { apiRequest } from "../services/api";
import { documentStatusLabel, formatBytes, formatDateTime } from "../lib/format";
import type {
  ChunkList,
  DocumentSummary,
  ExtractedContent,
  WorkspaceList,
} from "../types/api";

const inputClass =
  "w-full rounded-lg border border-edge bg-surface-950 px-3 py-2 text-sm text-slate-200 outline-none focus:border-accent-500/60";

type StatusTone = "neutral" | "accent" | "warn" | "danger";

function statusTone(status: string): StatusTone {
  if (status === "parsed") return "accent";
  if (status === "failed") return "danger";
  if (status === "parsing") return "warn";
  return "neutral";
}

export function DocumentsPage() {
  const [workspaces, setWorkspaces] = useState<WorkspaceList["items"]>([]);
  const [workspaceId, setWorkspaceId] = useState("");
  const [documents, setDocuments] = useState<DocumentSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [allowDuplicate, setAllowDuplicate] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState<DocumentSummary | null>(null);
  const [viewTarget, setViewTarget] = useState<DocumentSummary | null>(null);
  const [viewContent, setViewContent] = useState<ExtractedContent | null>(null);
  const [viewChunks, setViewChunks] = useState<ChunkList | null>(null);
  const [viewLoading, setViewLoading] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);

  const loadWorkspaces = useCallback(async () => {
    const result = await apiRequest<WorkspaceList>("/workspaces");
    setWorkspaces(result.items);
    setWorkspaceId((current) => current || result.items[0]?.id || "");
    return result.items;
  }, []);

  const loadDocuments = useCallback(async (id: string) => {
    if (!id) {
      setDocuments([]);
      return;
    }
    const result = await listDocuments(id);
    setDocuments(result.items);
  }, []);

  const reload = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const items = await loadWorkspaces();
      await loadDocuments(workspaceId || items[0]?.id || "");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not load documents.");
    } finally {
      setLoading(false);
    }
  }, [loadDocuments, loadWorkspaces, workspaceId]);

  useEffect(() => {
    // Initial load only; workspace changes are handled explicitly by selectWorkspace.
    void reload();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function selectWorkspace(id: string) {
    setWorkspaceId(id);
    setNotice(null);
    setError(null);
    try {
      await loadDocuments(id);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not load documents.");
    }
  }

  async function handleUpload(event: React.FormEvent) {
    event.preventDefault();
    const file = fileInput.current?.files?.[0];
    if (!file || !workspaceId) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await uploadDocument(workspaceId, file, allowDuplicate);
      setNotice(`Uploaded “${file.name}”. Encrypted locally; parse it to extract text.`);
      if (fileInput.current) fileInput.current.value = "";
      await loadDocuments(workspaceId);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Upload failed.");
    } finally {
      setBusy(false);
    }
  }

  async function handleParse(document: DocumentSummary) {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const updated = await parseDocument(document.workspace_id, document.id);
      setNotice(
        updated.status === "parsed"
          ? `Parsed “${updated.original_filename}” (${updated.chunk_count ?? 0} chunks).`
          : `Parsing failed for “${updated.original_filename}” (${updated.error_code ?? "unknown"}).`,
      );
      await loadDocuments(workspaceId);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Parse failed.");
    } finally {
      setBusy(false);
    }
  }

  async function handleDelete() {
    if (!deleteTarget) return;
    setBusy(true);
    setError(null);
    try {
      await deleteDocument(deleteTarget.workspace_id, deleteTarget.id);
      setNotice(`Deleted “${deleteTarget.original_filename}”. Encrypted blobs destroyed.`);
      await loadDocuments(workspaceId);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Delete failed.");
    } finally {
      setBusy(false);
      setDeleteTarget(null);
    }
  }

  async function openViewer(document: DocumentSummary) {
    setViewTarget(document);
    setViewContent(null);
    setViewChunks(null);
    setViewLoading(true);
    try {
      const [content, chunks] = await Promise.all([
        getExtractedContent(document.workspace_id, document.id),
        getChunks(document.workspace_id, document.id),
      ]);
      setViewContent(content);
      setViewChunks(chunks);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not load extracted content.");
      setViewTarget(null);
    } finally {
      setViewLoading(false);
    }
  }

  const activeWorkspace = workspaces.find((item) => item.id === workspaceId);

  return (
    <div>
      <PageHeader
        title="Documents"
        subtitle="Upload, parse and inspect workspace documents. Originals stay encrypted on this machine."
        actions={
          <button
            onClick={() => void reload()}
            className="flex items-center gap-2 rounded-lg border border-edge px-3 py-1.5 text-sm text-slate-300 hover:bg-surface-800"
            aria-label="Refresh document list"
          >
            <Icon name="refresh" size={15} />
            Refresh
          </button>
        }
      />

      <div className="space-y-5">
        {error ? <ErrorBanner message={error} onRetry={() => void reload()} /> : null}
        {notice ? (
          <div
            role="status"
            className="rounded-lg border border-accent-500/30 bg-accent-500/10 px-4 py-3 text-sm text-accent-300"
          >
            {notice}
          </div>
        ) : null}

        {loading ? (
          <Spinner label="Loading workspaces and documents…" />
        ) : workspaces.length === 0 ? (
          <EmptyState
            title="No workspaces"
            description="Create a workspace first; documents are always stored inside one."
          />
        ) : (
          <>
            <Card className="p-4">
              <div className="grid gap-3 md:grid-cols-2">
                <label className="block text-xs text-slate-400">
                  Workspace
                  <select
                    value={workspaceId}
                    onChange={(event) => void selectWorkspace(event.target.value)}
                    className={`${inputClass} mt-1`}
                  >
                    {workspaces.map((item) => (
                      <option key={item.id} value={item.id}>
                        {item.name} · {item.classification} · {item.mode}
                      </option>
                    ))}
                  </select>
                </label>
                <form onSubmit={handleUpload} className="block text-xs text-slate-400">
                  <label className="block" htmlFor="document-upload">
                    Supported file (PDF, DOCX, TXT)
                  </label>
                  <div className="mt-1 flex gap-2">
                    <input
                      id="document-upload"
                      ref={fileInput}
                      type="file"
                      accept=".pdf,.docx,.txt"
                      className="w-full rounded-lg border border-edge bg-surface-950 px-3 py-1.5 text-sm text-slate-300 file:mr-3 file:rounded file:border-0 file:bg-surface-800 file:px-2 file:py-1 file:text-xs file:text-slate-300"
                    />
                    <button
                      type="submit"
                      disabled={busy}
                      className="shrink-0 rounded-lg bg-accent-500 px-3 py-1.5 text-sm font-medium text-surface-950 hover:bg-accent-400 disabled:opacity-50"
                    >
                      {busy ? "Working…" : "Upload"}
                    </button>
                  </div>
                  <label className="mt-2 flex items-center gap-2 text-[11px] text-slate-500">
                    <input
                      type="checkbox"
                      checked={allowDuplicate}
                      onChange={(event) => setAllowDuplicate(event.target.checked)}
                    />
                    Allow duplicate content (same SHA-256 already in this workspace)
                  </label>
                </form>
              </div>
              {activeWorkspace ? (
                <p className="mt-3 border-t border-edge pt-3 text-[11px] text-slate-500">
                  {documents.length} document{documents.length === 1 ? "" : "s"} in{" "}
                  {activeWorkspace.name}. Type is detected from bytes; the declared name is never
                  trusted.
                </p>
              ) : null}
            </Card>

            {documents.length === 0 ? (
              <EmptyState
                title="No documents"
                description="Upload a PDF, DOCX or TXT file to store it encrypted and parse it locally."
              />
            ) : (
              <Card>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-sm">
                    <thead className="border-b border-edge text-[11px] uppercase tracking-wide text-slate-500">
                      <tr>
                        <th className="px-4 py-3 font-medium">File</th>
                        <th className="px-4 py-3 font-medium">Status</th>
                        <th className="px-4 py-3 font-medium">Size</th>
                        <th className="px-4 py-3 font-medium">Pages / chunks</th>
                        <th className="px-4 py-3 font-medium">Uploaded</th>
                        <th className="px-4 py-3 text-right font-medium">Actions</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-edge">
                      {documents.map((document) => (
                        <tr key={document.id} className="align-top">
                          <td className="px-4 py-3">
                            <p className="max-w-xs truncate text-slate-200" title={document.original_filename}>
                              {document.original_filename}
                            </p>
                            <p className="mt-0.5 font-mono text-[10px] text-slate-600">
                              {document.media_type} · {document.sha256.slice(0, 12)}…
                            </p>
                            {document.error_code ? (
                              <p className="mt-1 text-[11px] text-danger-400">{document.error_code}</p>
                            ) : null}
                          </td>
                          <td className="px-4 py-3">
                            <Badge tone={statusTone(document.status)}>
                              {documentStatusLabel(document.status)}
                            </Badge>
                          </td>
                          <td className="px-4 py-3 font-mono text-xs text-slate-400">
                            {formatBytes(document.size_bytes)}
                          </td>
                          <td className="px-4 py-3 font-mono text-xs text-slate-400">
                            {document.page_count ?? "—"} / {document.chunk_count ?? "—"}
                          </td>
                          <td className="px-4 py-3 text-xs text-slate-500">
                            {formatDateTime(document.created_at)}
                          </td>
                          <td className="px-4 py-3">
                            <div className="flex flex-wrap justify-end gap-2">
                              {document.status === "uploaded" || document.status === "failed" ? (
                                <button
                                  disabled={busy}
                                  onClick={() => void handleParse(document)}
                                  className="rounded border border-edge px-2 py-1 text-xs text-slate-300 hover:bg-surface-800 disabled:opacity-50"
                                >
                                  Parse
                                </button>
                              ) : null}
                              {document.status === "parsed" ? (
                                <button
                                  disabled={busy}
                                  onClick={() => void openViewer(document)}
                                  className="rounded border border-edge px-2 py-1 text-xs text-slate-300 hover:bg-surface-800 disabled:opacity-50"
                                >
                                  View
                                </button>
                              ) : null}
                              <button
                                disabled={busy}
                                onClick={() => setDeleteTarget(document)}
                                className="rounded px-2 py-1 text-xs text-slate-500 hover:bg-danger-400/10 hover:text-danger-400 disabled:opacity-50"
                              >
                                Delete
                              </button>
                            </div>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Card>
            )}
          </>
        )}
      </div>

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title={`Delete “${deleteTarget?.original_filename ?? ""}”?`}
        description="The encrypted original, extracted text, chunks, privacy reports and any approvals bound to this document are destroyed. This cannot be undone."
        confirmLabel="Delete document"
        destructive
        onConfirm={() => void handleDelete()}
        onCancel={() => setDeleteTarget(null)}
      />

      {viewTarget ? (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4"
          role="dialog"
          aria-modal="true"
          aria-labelledby="document-viewer-title"
        >
          <div className="flex max-h-[85vh] w-full max-w-3xl flex-col rounded-xl border border-edge bg-surface-900 p-5 shadow-2xl">
            <div className="flex items-start justify-between gap-4">
              <div className="min-w-0">
                <h2 id="document-viewer-title" className="truncate text-base font-semibold text-slate-100">
                  {viewTarget.original_filename}
                </h2>
                <p className="mt-1 text-xs text-slate-500">
                  {viewTarget.page_count ?? "—"} pages ·{" "}
                  {viewChunks?.chunk_count ?? viewTarget.chunk_count ?? "—"} chunks ·{" "}
                  {formatBytes(viewTarget.size_bytes)}
                </p>
              </div>
              <button
                onClick={() => setViewTarget(null)}
                className="shrink-0 rounded-lg border border-edge px-3 py-1.5 text-sm text-slate-300 hover:bg-surface-800"
              >
                Close
              </button>
            </div>
            <div className="scrollbar-thin mt-4 flex-1 overflow-y-auto">
              {viewLoading ? (
                <Spinner label="Decrypting extracted content…" />
              ) : (
                <>
                  <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                    Extracted text
                  </h3>
                  <pre className="mt-2 max-h-72 overflow-auto whitespace-pre-wrap break-words rounded-lg border border-edge bg-surface-950 p-4 font-mono text-xs text-slate-200">
                    {viewContent?.text || "(no extracted text)"}
                  </pre>
                  {viewChunks && viewChunks.items.length > 0 ? (
                    <>
                      <h3 className="mt-4 text-xs font-semibold uppercase tracking-wide text-slate-500">
                        Chunks
                      </h3>
                      <ul className="mt-2 space-y-2">
                        {viewChunks.items.slice(0, 50).map((chunk) => (
                          <li
                            key={chunk.chunk_id}
                            className="rounded-lg border border-edge bg-surface-950 p-3"
                          >
                            <p className="text-[10px] uppercase tracking-wide text-slate-600">
                              #{chunk.ordinal} · {chunk.kind} · ~{chunk.token_estimate} tokens
                              {chunk.page_start ? ` · p${chunk.page_start}` : ""}
                            </p>
                            {chunk.heading_path.length ? (
                              <p className="mt-0.5 text-[11px] text-accent-400">
                                {chunk.heading_path.join(" › ")}
                              </p>
                            ) : null}
                            <p className="mt-1 line-clamp-3 text-xs text-slate-400">
                              {chunk.text.slice(0, 400)}
                            </p>
                          </li>
                        ))}
                      </ul>
                    </>
                  ) : null}
                </>
              )}
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
