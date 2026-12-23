import { useCallback, useEffect, useState } from "react";
import { Badge, Card, EmptyState, ErrorBanner, PageHeader, Spinner } from "../components/ui";
import { Icon } from "../components/Icon";
import { getBrokeredResult, getResultSummaries, getWorkspaces } from "../services/history";
import type { BrokeredResult, ResultSummary } from "../services/history";
import type { WorkspaceList } from "../types/api";
import { formatDateTime } from "../lib/format";

const inputClass =
  "w-full rounded-lg border border-edge bg-surface-950 px-3 py-2 text-sm text-slate-200 outline-none focus:border-accent-500/60";

export function ResultsPage() {
  const [workspaces, setWorkspaces] = useState<WorkspaceList["items"]>([]);
  const [workspaceId, setWorkspaceId] = useState("");
  const [results, setResults] = useState<ResultSummary[]>([]);
  const [selected, setSelected] = useState<BrokeredResult | null>(null);
  const [loading, setLoading] = useState(true);
  const [detailLoading, setDetailLoading] = useState(false);
  const [showMasked, setShowMasked] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const workspaceResult = await getWorkspaces();
      setWorkspaces(workspaceResult.items);
      const id = workspaceId || workspaceResult.items[0]?.id || "";
      setWorkspaceId(id);
      if (id) setResults((await getResultSummaries(id)).items);
      else setResults([]);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not load results.");
    } finally {
      setLoading(false);
    }
  }, [workspaceId]);

  useEffect(() => {
    void load();
  }, [load]);

  async function selectWorkspace(id: string) {
    setWorkspaceId(id);
    setSelected(null);
    setError(null);
    setLoading(true);
    try {
      setResults(id ? (await getResultSummaries(id)).items : []);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not load results.");
    } finally {
      setLoading(false);
    }
  }

  async function openResult(result: ResultSummary) {
    if (!workspaceId) return;
    setSelected(null);
    setShowMasked(false);
    setDetailLoading(true);
    setError(null);
    try {
      setSelected(await getBrokeredResult(workspaceId, result.result_id, true));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not load encrypted result.");
    } finally {
      setDetailLoading(false);
    }
  }

  return (
    <div>
      <PageHeader
        title="Results"
        subtitle="Provider responses are encrypted at rest and shown as untrusted suggestions. Verify claims against local sources."
        actions={
          <button
            onClick={() => void load()}
            className="flex items-center gap-2 rounded-lg border border-edge px-3 py-1.5 text-sm text-slate-300 hover:bg-surface-800"
          >
            <Icon name="refresh" size={15} /> Refresh
          </button>
        }
      />
      {error ? <ErrorBanner message={error} onRetry={() => void load()} /> : null}
      {detailLoading ? <Spinner label="Decrypting selected result…" /> : null}

      {loading ? (
        <Spinner label="Loading result index…" />
      ) : workspaces.length === 0 ? (
        <EmptyState title="No workspaces" description="Create a workspace to view result history." />
      ) : (
        <div className="space-y-4">
          <label className="block max-w-md text-xs text-slate-400">
            Workspace
            <select
              value={workspaceId}
              onChange={(event) => void selectWorkspace(event.target.value)}
              className={`${inputClass} mt-1`}
            >
              {workspaces.map((workspace) => (
                <option key={workspace.id} value={workspace.id}>
                  {workspace.name}
                </option>
              ))}
            </select>
          </label>
          {results.length === 0 ? (
            <EmptyState
              title="No stored results"
              description="Results appear after an approved provider request completes. Egress remains disabled by default."
            />
          ) : (
            <Card>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead className="border-b border-edge text-[11px] uppercase tracking-wide text-slate-500">
                    <tr>
                      <th className="px-4 py-3 font-medium">Received</th>
                      <th className="px-4 py-3 font-medium">Task</th>
                      <th className="px-4 py-3 font-medium">Agent</th>
                      <th className="px-4 py-3 font-medium">Provider / model</th>
                      <th className="px-4 py-3 font-medium">Validation</th>
                      <th className="px-4 py-3 text-right font-medium">Open</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-edge">
                    {results.map((result) => (
                      <tr key={result.result_id}>
                        <td className="whitespace-nowrap px-4 py-3 text-xs text-slate-500">
                          {formatDateTime(result.received_at)}
                        </td>
                        <td className="px-4 py-3 text-xs text-slate-300">{result.task}</td>
                        <td className="px-4 py-3 text-xs text-slate-400">{result.agent}</td>
                        <td className="px-4 py-3 text-xs text-slate-500">
                          {result.provider}{result.model ? ` / ${result.model}` : ""}
                        </td>
                        <td className="px-4 py-3">
                          <Badge tone={result.status === "suggested" ? "warn" : "danger"}>
                            {result.status}
                          </Badge>
                        </td>
                        <td className="px-4 py-3 text-right">
                          <button
                            onClick={() => void openResult(result)}
                            className="rounded border border-edge px-2 py-1 text-xs text-slate-300 hover:bg-surface-800"
                          >
                            Open
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          )}

          {selected ? (
            <Card className="p-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="text-sm font-semibold text-slate-200">Untrusted provider response</h2>
                  <p className="mt-1 text-[11px] text-slate-500">
                    {selected.provider} / {selected.model} · {selected.agent} · {" "}
                    {formatDateTime(selected.received_at)}
                  </p>
                </div>
                <Badge tone={selected.status === "suggested" ? "warn" : "danger"}>
                  {selected.status}
                </Badge>
              </div>
              <p className="mt-3 text-xs text-warn-400">
                This is untrusted model output, not verified fact or executable instruction. Check
                claims against local source material.
              </p>
              {selected.restored_text !== undefined && selected.restored_text !== null ? (
                <div className="mt-3 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-accent-500/30 bg-accent-500/10 px-3 py-2">
                  <span className="text-xs text-accent-300">Real values restored on this computer only · {selected.restored_count ?? 0} restored · {selected.unresolved_count ?? 0} unresolved</span>
                  <button type="button" onClick={() => setShowMasked((value) => !value)} className="text-xs text-accent-300 hover:underline">
                    {showMasked ? "Show restored text" : "Show masked version"}
                  </button>
                  <button type="button" onClick={() => void navigator.clipboard.writeText(showMasked ? selected.text : selected.restored_text ?? selected.text)} className="text-xs text-slate-300 hover:underline">Copy visible text</button>
                </div>
              ) : null}
              {selected.leak_categories.length || selected.injection_signals.length ? (
                <div className="mt-3 rounded border border-danger-400/30 bg-danger-400/10 p-3 text-xs text-danger-300">
                  Flags: {[...selected.leak_categories, ...selected.injection_signals].join(", ")}
                </div>
              ) : null}
              <pre className="mt-3 max-h-[32rem] overflow-auto whitespace-pre-wrap break-words rounded-lg border border-edge bg-surface-950 p-4 font-mono text-xs text-slate-200">
                {selected.restored_text && !showMasked ? selected.restored_text : selected.text}
              </pre>
              {selected.source_refs.length ? (
                <div className="mt-3">
                  <h3 className="text-xs font-semibold text-slate-300">Source references</h3>
                  <ul className="mt-1 space-y-1 text-[11px] text-slate-500">
                    {selected.source_refs.map((source, index) => (
                      <li key={`${String(source.chunk_id)}-${index}`}>
                        {String(source.filename)} · chars {String(source.char_start)}–
                        {String(source.char_end)}
                      </li>
                    ))}
                  </ul>
                </div>
              ) : null}
              <p className="mt-3 font-mono text-[10px] text-slate-600">
                Result {selected.result_id} · payload {selected.payload_hash}
              </p>
            </Card>
          ) : null}
        </div>
      )}
    </div>
  );
}
