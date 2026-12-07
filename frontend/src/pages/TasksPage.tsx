import { useCallback, useEffect, useState } from "react";
import { Badge, Card, EmptyState, ErrorBanner, PageHeader, Spinner } from "../components/ui";
import { Icon } from "../components/Icon";
import { getTaskRuns, getWorkspaces } from "../services/history";
import type { TaskRun } from "../services/history";
import type { WorkspaceList } from "../types/api";
import { formatDateTime } from "../lib/format";

const inputClass =
  "w-full rounded-lg border border-edge bg-surface-950 px-3 py-2 text-sm text-slate-200 outline-none focus:border-accent-500/60";

function taskTone(status: string): "neutral" | "accent" | "warn" | "danger" {
  if (status === "completed") return "accent";
  if (status === "running") return "warn";
  if (status === "blocked" || status === "failed") return "danger";
  return "neutral";
}

export function TasksPage() {
  const [workspaces, setWorkspaces] = useState<WorkspaceList["items"]>([]);
  const [workspaceId, setWorkspaceId] = useState("");
  const [tasks, setTasks] = useState<TaskRun[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const workspaceResult = await getWorkspaces();
      setWorkspaces(workspaceResult.items);
      const id = workspaceId || workspaceResult.items[0]?.id || "";
      setWorkspaceId(id);
      if (id) {
        const result = await getTaskRuns(id);
        setTasks(result.items);
        setTotal(result.total);
      } else {
        setTasks([]);
        setTotal(0);
      }
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not load task history.");
    } finally {
      setLoading(false);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [workspaceId]);

  useEffect(() => {
    void load();
  }, [load]);

  async function selectWorkspace(id: string) {
    setWorkspaceId(id);
    setError(null);
    setLoading(true);
    try {
      const result = id
        ? await getTaskRuns(id)
        : { items: [], total: 0, limit: 100, offset: 0 };
      setTasks(result.items);
      setTotal(result.total);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not load task history.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div>
      <PageHeader
        title="Task Monitor"
        subtitle="Actual approved execution attempts only. Runs are synchronous; this page shows persisted history, not a live scheduler."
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
        <Spinner label="Loading persisted task history…" />
      ) : workspaces.length === 0 ? (
        <EmptyState title="No workspaces" description="Create a workspace to view task history." />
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
          {tasks.length === 0 ? (
            <EmptyState
              title="No execution attempts"
              description="Tasks appear here only after an approved execution is attempted from the Approval Center. Preview creation alone does not create a task."
            />
          ) : (
            <Card>
              <div className="flex items-center justify-between border-b border-edge px-4 py-3">
                <h2 className="text-sm font-semibold text-slate-200">Execution history</h2>
                <span className="text-xs text-slate-500">{total} attempts</span>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead className="border-b border-edge text-[11px] uppercase tracking-wide text-slate-500">
                    <tr>
                      <th className="px-4 py-3 font-medium">Started</th>
                      <th className="px-4 py-3 font-medium">Agent / task</th>
                      <th className="px-4 py-3 font-medium">Provider</th>
                      <th className="px-4 py-3 font-medium">Status</th>
                      <th className="px-4 py-3 font-medium">Result</th>
                      <th className="px-4 py-3 font-medium">Payload hash</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-edge">
                    {tasks.map((task) => (
                      <tr key={task.id} className="align-top">
                        <td className="whitespace-nowrap px-4 py-3 text-xs text-slate-500">
                          {formatDateTime(task.started_at)}
                        </td>
                        <td className="px-4 py-3">
                          <p className="text-xs text-slate-300">{task.agent}</p>
                          <p className="mt-1 max-w-xs text-[11px] text-slate-500">{task.task}</p>
                        </td>
                        <td className="px-4 py-3 text-xs text-slate-400">
                          {task.provider}{task.model ? ` / ${task.model}` : ""}
                        </td>
                        <td className="px-4 py-3">
                          <Badge tone={taskTone(task.status)}>{task.status}</Badge>
                          {task.error_code ? (
                            <p className="mt-1 text-[10px] text-danger-400">{task.error_code}</p>
                          ) : null}
                        </td>
                        <td className="px-4 py-3 font-mono text-[11px] text-slate-500">
                          {task.result_id ? `${task.result_status} · ${task.result_id.slice(0, 8)}…` : "—"}
                        </td>
                        <td className="px-4 py-3 font-mono text-[10px] text-slate-600">
                          {task.payload_hash.slice(0, 12)}…
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          )}
        </div>
      )}
    </div>
  );
}
