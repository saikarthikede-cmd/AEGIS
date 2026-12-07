import { useCallback, useEffect, useState } from "react";
import { Badge, Card, ErrorBanner, PageHeader, Spinner } from "../components/ui";
import { Icon } from "../components/Icon";
import { getAgents } from "../services/history";
import type { AgentSummary } from "../services/history";

export function AgentsPage() {
  const [agents, setAgents] = useState<AgentSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const result = await getAgents();
      setAgents(result.items);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not load agents.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <div>
      <PageHeader
        title="Agent Manager"
        subtitle="Fixed, specialized reviewers. Agents have no direct file, key, token-map or system access."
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
      {loading ? (
        <Spinner label="Loading fixed agent registry…" />
      ) : agents.length === 0 ? (
        <Card className="p-5 text-sm text-slate-500">No agents are registered.</Card>
      ) : (
        <div className="grid gap-4 lg:grid-cols-2">
          {agents.map((agent) => (
            <Card key={agent.name} className="p-4">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <h2 className="text-sm font-semibold text-slate-200">{agent.title}</h2>
                  <p className="mt-1 font-mono text-[11px] text-slate-600">{agent.name}</p>
                </div>
                <Badge tone="accent">Allowlisted</Badge>
              </div>
              <p className="mt-3 text-sm leading-relaxed text-slate-400">{agent.description}</p>
              <div className="mt-3 border-t border-edge pt-3 text-[11px] text-slate-500">
                Execution: {agent.execution_mode}. Any external request requires a separately
                reviewed, exact-payload approval.
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
