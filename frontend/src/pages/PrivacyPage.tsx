import { useCallback, useEffect, useState } from "react";
import { Badge, Card, EmptyState, ErrorBanner, PageHeader, Spinner } from "../components/ui";
import { Icon } from "../components/Icon";
import { apiRequest } from "../services/api";
import { listDocuments } from "../services/documents";
import {
  downloadMaskedDocument,
  getPrivacyReport,
  sanitizeDocument,
  scanDocument,
} from "../services/privacy";
import type {
  DocumentSummary,
  PrivacyReport,
  SanitizedContent,
  WorkspaceList,
} from "../types/api";

const inputClass =
  "w-full rounded-lg border border-edge bg-surface-950 px-3 py-2 text-sm text-slate-200 outline-none focus:border-accent-500/60";

export function PrivacyPage() {
  const [workspaces, setWorkspaces] = useState<WorkspaceList["items"]>([]);
  const [workspaceId, setWorkspaceId] = useState("");
  const [documents, setDocuments] = useState<DocumentSummary[]>([]);
  const [documentId, setDocumentId] = useState("");
  const [report, setReport] = useState<PrivacyReport | null>(null);
  const [sanitized, setSanitized] = useState<SanitizedContent | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [downloading, setDownloading] = useState(false);

  const loadDocuments = useCallback(async (id: string) => {
    if (!id) {
      setDocuments([]);
      setDocumentId("");
      return;
    }
    const result = await listDocuments(id);
    const parsed = result.items.filter((item) => item.status === "parsed");
    setDocuments(parsed);
    setDocumentId((current) =>
      parsed.some((item) => item.id === current) ? current : parsed[0]?.id || "",
    );
  }, []);

  const reload = useCallback(async () => {
    setLoading(true);
    setError(null);
    setReport(null);
    setSanitized(null);
    try {
      const result = await apiRequest<WorkspaceList>("/workspaces");
      setWorkspaces(result.items);
      const id = workspaceId || result.items[0]?.id || "";
      setWorkspaceId(id);
      await loadDocuments(id);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not load workspaces.");
    } finally {
      setLoading(false);
    }
  }, [loadDocuments, workspaceId]);

  useEffect(() => {
    void reload();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function selectWorkspace(id: string) {
    setWorkspaceId(id);
    setReport(null);
    setSanitized(null);
    setNotice(null);
    setError(null);
    try {
      await loadDocuments(id);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not load documents.");
    }
  }

  async function handleScan() {
    if (!workspaceId || !documentId) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    setSanitized(null);
    try {
      setReport(await scanDocument(workspaceId, documentId));
      setNotice("Local scan complete. Findings are metadata only; raw values are never returned.");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Scan failed.");
    } finally {
      setBusy(false);
    }
  }

  async function handleSanitize() {
    if (!workspaceId || !documentId) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const result = await sanitizeDocument(workspaceId, documentId);
      setSanitized(result);
      setNotice(
        `Sanitized: ${result.redacted_count} secret(s) redacted, ${result.tokenized_count} PII value(s) tokenized.`,
      );
      // Refresh the report so the sanitized action is reflected.
      setReport(await getPrivacyReport(workspaceId, documentId));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Sanitization failed.");
    } finally {
      setBusy(false);
    }
  }

  async function handleDownloadMasked() {
    if (!workspaceId || !documentId) return;
    setDownloading(true);
    setError(null);
    setNotice(null);
    try {
      await downloadMaskedDocument(workspaceId, documentId);
      setNotice("Masked copy downloaded. It contains AEGIS markers, not the original values.");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not download the masked copy.");
    } finally {
      setDownloading(false);
    }
  }

  return (
    <div>
      <PageHeader
        title="Privacy Center"
        subtitle="Detect PII and secrets locally, then irreversibly redact secrets and tokenize reversible PII. Nothing leaves this machine."
        actions={
          <button
            onClick={() => void reload()}
            className="flex items-center gap-2 rounded-lg border border-edge px-3 py-1.5 text-sm text-slate-300 hover:bg-surface-800"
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
            description="Create a workspace and parse a document before scanning for sensitive content."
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
                        {item.name} · {item.classification}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="block text-xs text-slate-400">
                  Parsed document
                  <select
                    value={documentId}
                    onChange={(event) => {
                      setDocumentId(event.target.value);
                      setReport(null);
                      setSanitized(null);
                    }}
                    disabled={documents.length === 0}
                    className={`${inputClass} mt-1 disabled:opacity-50`}
                  >
                    {documents.length === 0 ? (
                      <option value="">No parsed documents</option>
                    ) : (
                      documents.map((item) => (
                        <option key={item.id} value={item.id}>
                          {item.original_filename}
                        </option>
                      ))
                    )}
                  </select>
                </label>
              </div>
              <div className="mt-3 flex flex-wrap gap-2 border-t border-edge pt-3">
                <button
                  disabled={busy || !documentId}
                  onClick={() => void handleScan()}
                  className="rounded-lg bg-accent-500 px-3 py-1.5 text-sm font-medium text-surface-950 hover:bg-accent-400 disabled:opacity-50"
                >
                  {busy ? "Working…" : "Scan for sensitive content"}
                </button>
                <button
                  disabled={busy || !documentId}
                  onClick={() => void handleSanitize()}
                  className="rounded-lg border border-edge px-3 py-1.5 text-sm text-slate-300 hover:bg-surface-800 disabled:opacity-50"
                >
                  Sanitize (redact + tokenize)
                </button>
                <button
                  disabled={downloading || busy || !documentId || !sanitized}
                  onClick={() => void handleDownloadMasked()}
                  title={sanitized ? undefined : "Sanitize the document first"}
                  className="flex items-center gap-1.5 rounded-lg border border-edge px-3 py-1.5 text-sm text-slate-300 hover:bg-surface-800 disabled:opacity-50"
                >
                  <Icon name="documents" size={14} />
                  {downloading ? "Downloading…" : "Download masked copy"}
                </button>
              </div>
            </Card>

            {report ? (
              <Card className="p-4">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <h2 className="text-sm font-semibold text-slate-200">Detection report</h2>
                  <div className="flex items-center gap-2">
                    <Badge tone="neutral">{report.finding_count} findings</Badge>
                    <Badge tone={report.has_secrets ? "danger" : "accent"}>
                      {report.has_secrets ? "Secrets present" : "No secrets"}
                    </Badge>
                  </div>
                </div>
                {report.finding_count === 0 ? (
                  <p className="mt-3 text-sm text-slate-500">
                    No sensitive spans detected. Detection is pattern-based and not exhaustive.
                  </p>
                ) : (
                  <>
                    <div className="mt-3 flex flex-wrap gap-2">
                      {Object.entries(report.by_category).map(([category, count]) => (
                        <span
                          key={category}
                          className="rounded-full border border-edge bg-surface-800 px-2.5 py-0.5 text-[11px] text-slate-300"
                        >
                          {category}: {count}
                        </span>
                      ))}
                    </div>
                    <div className="mt-3 overflow-x-auto">
                      <table className="w-full text-left text-xs">
                        <thead className="border-b border-edge uppercase tracking-wide text-slate-500">
                          <tr>
                            <th className="px-3 py-2 font-medium">Category</th>
                            <th className="px-3 py-2 font-medium">Detector</th>
                            <th className="px-3 py-2 font-medium">Line</th>
                            <th className="px-3 py-2 font-medium">Span</th>
                            <th className="px-3 py-2 font-medium">Confidence</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-edge">
                          {report.findings.map((finding, index) => (
                            <tr key={`${finding.category}-${finding.start}-${index}`}>
                              <td className="px-3 py-2 text-slate-300">{finding.category}</td>
                              <td className="px-3 py-2 font-mono text-slate-500">
                                {finding.detector}
                              </td>
                              <td className="px-3 py-2 font-mono text-slate-500">{finding.line}</td>
                              <td className="px-3 py-2 font-mono text-slate-500">
                                {finding.start}–{finding.end}
                              </td>
                              <td className="px-3 py-2 font-mono text-slate-500">
                                {finding.confidence.toFixed(2)}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </>
                )}
                <p className="mt-3 text-[11px] text-slate-500">
                  Reports store span positions and categories only; raw values are never returned by
                  the API.
                </p>
              </Card>
            ) : null}

            {sanitized ? (
              <Card className="p-4">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <h2 className="text-sm font-semibold text-slate-200">Sanitized output</h2>
                  <div className="flex items-center gap-2">
                    <Badge tone="danger">{sanitized.redacted_count} redacted</Badge>
                    <Badge tone="warn">{sanitized.tokenized_count} tokenized</Badge>
                  </div>
                </div>
                <pre className="mt-3 max-h-96 overflow-auto whitespace-pre-wrap break-words rounded-lg border border-edge bg-surface-950 p-4 font-mono text-xs text-slate-200">
                  {sanitized.text}
                </pre>
                <p className="mt-2 text-[11px] text-slate-500">
                  Secrets become <span className="font-mono">[REDACTED:category]</span>; reversible
                  PII becomes opaque <span className="font-mono">[[AEGIS:TOKEN:…]]</span> values whose
                  mapping stays encrypted and local.
                </p>
              </Card>
            ) : null}
          </>
        )}
      </div>
    </div>
  );
}
