import { useCallback, useEffect, useState } from "react";
import { Badge, Card, EmptyState, ErrorBanner, PageHeader, Spinner } from "../components/ui";
import { Icon } from "../components/Icon";
import { apiRequest } from "../services/api";
import { assembleContext, buildIndex, getModelStatus, semanticSearch } from "../services/intelligence";
import type {
  ContextResponse,
  ModelStatus,
  SearchResponse,
  WorkspaceList,
} from "../types/api";

const inputClass =
  "w-full rounded-lg border border-edge bg-surface-950 px-3 py-2 text-sm text-slate-200 outline-none focus:border-accent-500/60";

export function IntelligencePage() {
  const [workspaces, setWorkspaces] = useState<WorkspaceList["items"]>([]);
  const [workspaceId, setWorkspaceId] = useState("");
  const [model, setModel] = useState<ModelStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [query, setQuery] = useState("");
  const [maxTokens, setMaxTokens] = useState(2048);
  const [results, setResults] = useState<SearchResponse | null>(null);
  const [context, setContext] = useState<ContextResponse | null>(null);

  const loadModel = useCallback(async (id: string) => {
    if (!id) {
      setModel(null);
      return;
    }
    try {
      setModel(await getModelStatus(id));
    } catch {
      // A missing workspace or unprovisioned model should not blank the page.
      setModel({ available: false, model_name: "unavailable", dimension: 0 });
    }
  }, []);

  const reload = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const result = await apiRequest<WorkspaceList>("/workspaces");
      setWorkspaces(result.items);
      const id = workspaceId || result.items[0]?.id || "";
      setWorkspaceId(id);
      await loadModel(id);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not load workspaces.");
    } finally {
      setLoading(false);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [loadModel, workspaceId]);

  useEffect(() => {
    void reload();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function selectWorkspace(id: string) {
    setWorkspaceId(id);
    setResults(null);
    setContext(null);
    setNotice(null);
    setError(null);
    await loadModel(id);
  }

  async function handleBuildIndex() {
    if (!workspaceId) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const build = await buildIndex(workspaceId);
      setNotice(`Indexed ${build.chunk_count} chunks (generation ${build.generation.slice(0, 12)}…).`);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not build the index.");
    } finally {
      setBusy(false);
    }
  }

  async function handleSearch() {
    if (!workspaceId || !query.trim()) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    setContext(null);
    try {
      setResults(await semanticSearch(workspaceId, query.trim()));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Search failed.");
    } finally {
      setBusy(false);
    }
  }

  async function handleAssemble() {
    if (!workspaceId || !query.trim()) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      setContext(await assembleContext(workspaceId, query.trim(), maxTokens));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Context assembly failed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <PageHeader
        title="Intelligence"
        subtitle="Local retrieval: build an encrypted workspace index, then search or assemble task-scoped context. No network access."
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
          <Spinner label="Loading workspaces and model status…" />
        ) : workspaces.length === 0 ? (
          <EmptyState
            title="No workspaces"
            description="Create a workspace and add parsed documents before indexing."
          />
        ) : (
          <>
            <Card className="p-4">
              <div className="flex flex-wrap items-start justify-between gap-4">
                <div>
                  <h2 className="text-sm font-semibold text-slate-200">Local embedding model</h2>
                  <p className="mt-1 text-xs text-slate-500">
                    {model?.model_name ?? "unknown"} · {model?.dimension || "?"} dimensions
                  </p>
                </div>
                <Badge tone={model?.available ? "accent" : "warn"}>
                  {model?.available ? "Available" : "Not provisioned"}
                </Badge>
              </div>
              {!model?.available ? (
                <p className="mt-3 border-t border-edge pt-3 text-[11px] text-warn-400">
                  Provision the pinned model explicitly (
                  <span className="font-mono">aegis-provision-embedding-model --download</span>).
                  AEGIS never downloads weights implicitly at runtime.
                </p>
              ) : null}
            </Card>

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
                        {item.name} · {item.mode}
                      </option>
                    ))}
                  </select>
                </label>
                <div className="flex items-end">
                  <button
                    disabled={busy || !model?.available}
                    onClick={() => void handleBuildIndex()}
                    className="rounded-lg bg-accent-500 px-3 py-2 text-sm font-medium text-surface-950 hover:bg-accent-400 disabled:opacity-50"
                  >
                    {busy ? "Working…" : "Build / rebuild index"}
                  </button>
                </div>
              </div>
              <p className="mt-2 text-[11px] text-slate-500">
                The index is rebuilt per workspace and stored encrypted. Adding or editing documents
                marks it stale until rebuilt.
              </p>
            </Card>

            <Card className="p-4">
              <h2 className="text-sm font-semibold text-slate-200">Semantic search</h2>
              <div className="mt-3 grid gap-3 md:grid-cols-[1fr_auto_auto]">
                <label className="block text-xs text-slate-400">
                  Query
                  <input
                    value={query}
                    onChange={(event) => setQuery(event.target.value)}
                    maxLength={8000}
                    placeholder="What should local retrieval look for?"
                    className={`${inputClass} mt-1`}
                  />
                </label>
                <label className="block text-xs text-slate-400">
                  Max tokens
                  <input
                    type="number"
                    min={1}
                    max={32768}
                    value={maxTokens}
                    onChange={(event) => setMaxTokens(Number(event.target.value) || 2048)}
                    className={`${inputClass} mt-1 w-28`}
                  />
                </label>
                <div className="flex items-end gap-2">
                  <button
                    disabled={busy || !model?.available || !query.trim()}
                    onClick={() => void handleSearch()}
                    className="rounded-lg border border-edge px-3 py-2 text-sm text-slate-300 hover:bg-surface-800 disabled:opacity-50"
                  >
                    Search
                  </button>
                  <button
                    disabled={busy || !model?.available || !query.trim()}
                    onClick={() => void handleAssemble()}
                    className="rounded-lg bg-accent-500 px-3 py-2 text-sm font-medium text-surface-950 hover:bg-accent-400 disabled:opacity-50"
                  >
                    Assemble context
                  </button>
                </div>
              </div>
            </Card>

            {context ? (
              <Card className="p-4">
                <div className="flex items-center justify-between gap-3">
                  <h2 className="text-sm font-semibold text-slate-200">Assembled context</h2>
                  <Badge tone="accent">~{context.estimated_tokens} tokens</Badge>
                </div>
                <pre className="mt-3 max-h-80 overflow-auto whitespace-pre-wrap break-words rounded-lg border border-edge bg-surface-950 p-4 font-mono text-xs text-slate-200">
                  {context.text || "(no context assembled)"}
                </pre>
                <p className="mt-2 text-[11px] text-slate-500">
                  {context.included_chunk_ids.length} chunks included ·{" "}
                  {context.excluded_chunk_ids.length} excluded by budget
                </p>
              </Card>
            ) : null}

            {results ? (
              <Card>
                <div className="flex items-center justify-between border-b border-edge px-4 py-3">
                  <h2 className="text-sm font-semibold text-slate-200">
                    Results for “{results.query}”
                  </h2>
                  <span className="text-xs text-slate-500">{results.hits.length} hits</span>
                </div>
                <div className="p-4">
                  {results.hits.length === 0 ? (
                    <p className="text-sm text-slate-500">No matches in the local index.</p>
                  ) : (
                    <ul className="space-y-3">
                      {results.hits.map((hit) => (
                        <li
                          key={hit.chunk_id}
                          className="rounded-lg border border-edge bg-surface-950 p-3"
                        >
                          <div className="flex items-center justify-between gap-3">
                            <p className="truncate text-xs text-slate-300" title={hit.original_filename}>
                              {hit.original_filename}
                            </p>
                            <Badge tone="neutral">{hit.score.toFixed(3)}</Badge>
                          </div>
                          {hit.heading_path.length ? (
                            <p className="mt-1 text-[11px] text-accent-400">
                              {hit.heading_path.join(" › ")}
                            </p>
                          ) : null}
                          <p className="mt-1 text-xs text-slate-400">{hit.text.slice(0, 500)}</p>
                          <p className="mt-1 font-mono text-[10px] text-slate-600">
                            chars {hit.char_start}–{hit.char_end}
                            {hit.page_start ? ` · p${hit.page_start}` : ""}
                          </p>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </Card>
            ) : null}
          </>
        )}
      </div>
    </div>
  );
}
