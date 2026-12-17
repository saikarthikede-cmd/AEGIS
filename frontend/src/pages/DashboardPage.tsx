import { Link } from "react-router-dom";
import { useEffect, useState } from "react";
import { Badge, Card, EmptyState, ErrorBanner, PageHeader, Spinner } from "../components/ui";
import { Icon } from "../components/Icon";
import { useHealth } from "../app/HealthContext";
import { useWorkspaces } from "../hooks/useWorkspaces";
import { apiRequest } from "../services/api";
import { sendingStatus } from "../lib/approvalMessages";
import { formatDate, modeLabel } from "../lib/format";

interface ProviderStatus {
  egress_enabled: boolean;
}

function Stat({
  label,
  value,
  hint,
}: {
  label: string;
  value: string;
  hint?: string;
}) {
  return (
    <Card className="p-4">
      <p className="text-[10px] uppercase tracking-[0.16em] text-slate-500">{label}</p>
      <p className="mt-2 text-2xl font-semibold tracking-tight text-slate-100">{value}</p>
      {hint ? <p className="mt-1 text-xs text-slate-500">{hint}</p> : null}
    </Card>
  );
}

export function DashboardPage() {
  const { health, loading: healthLoading, error: healthError, refresh } = useHealth();
  const { workspaces, loading, error } = useWorkspaces();
  const [egressEnabled, setEgressEnabled] = useState<boolean | null>(null);

  useEffect(() => {
    apiRequest<ProviderStatus>("/providers/groq")
      .then((status) => setEgressEnabled(status.egress_enabled))
      .catch(() => setEgressEnabled(null));
  }, []);

  return (
    <div>
      <PageHeader
        title="Dashboard"
        subtitle="Local context orchestration status for this installation."
        actions={
          <button
            onClick={refresh}
            className="flex items-center gap-2 rounded-lg border border-edge px-3 py-1.5 text-sm text-slate-300 hover:bg-surface-800"
          >
            <Icon name="refresh" size={15} />
            Refresh
          </button>
        }
      />
      <Card className="mb-5 flex items-center justify-between gap-4 p-3">
        <div>
          <p className="text-xs font-medium text-slate-200">External sending</p>
          <p className="mt-0.5 text-[11px] text-slate-500">{sendingStatus(egressEnabled).description}</p>
        </div>
        <Badge tone={egressEnabled ? "warn" : "accent"}>{sendingStatus(egressEnabled).label}</Badge>
      </Card>

      <div className="space-y-5">
        {healthError ? <ErrorBanner message={healthError} onRetry={refresh} /> : null}

        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
          <Stat
            label="Operating mode"
            value={health ? modeLabel(health.operating_mode) : healthLoading ? "…" : "Offline"}
            hint={
              health?.operating_mode === "strict_local"
                ? "The installation defaults to local-only operation"
                : "Workspace settings and signed approval still control each disclosure"
            }
          />
          <Stat
            label="Workspaces"
            value={loading ? "…" : String(workspaces.length)}
            hint="Isolated encrypted namespaces"
          />
          <Stat
            label="Documents indexed"
            value="—"
            hint="Not yet counted on this dashboard"
          />
          <Stat label="Pending approvals" value="—" hint="Shown in the Approval Center" />
        </div>

        <div className="grid grid-cols-1 gap-4 xl:grid-cols-3">
          <Card className="xl:col-span-2">
            <div className="flex items-center justify-between border-b border-edge px-4 py-3">
              <h2 className="text-sm font-semibold text-slate-200">Security posture</h2>
              <Badge tone={health?.status === "ok" ? "accent" : "danger"}>
                {health?.status === "ok" ? "Controls healthy" : "Needs attention"}
              </Badge>
            </div>
            <div className="space-y-3 p-4 text-sm">
              <div className="flex items-center justify-between">
                <span className="text-slate-400">Metadata store (non-sensitive)</span>
                <span className="font-mono text-xs text-slate-300">
                  SQLite · WAL · {health?.checks.database ?? "?"}
                </span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-slate-400">Master key custody</span>
                <span className="font-mono text-xs text-slate-300">
                  DPAPI (current Windows user) · {health?.checks.keyring ?? "?"}
                </span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-slate-400">Blob encryption</span>
                <span className="font-mono text-xs text-slate-300">AES-256-GCM · per-workspace key</span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-slate-400">Local API authentication</span>
                <span className="font-mono text-xs text-slate-300">Per-install token</span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-slate-400">Audit integrity</span>
                <span className="font-mono text-xs text-slate-300">SHA-256 hash chain</span>
              </div>
            </div>
          </Card>

          <Card>
            <div className="border-b border-edge px-4 py-3">
              <h2 className="text-sm font-semibold text-slate-200">Foundation scope</h2>
            </div>
            <div className="space-y-3 p-4 text-xs">
              <div>
                <p className="mb-1.5 text-[10px] uppercase tracking-widest text-accent-400">
                  Implemented workflows
                </p>
                <ul className="space-y-1 text-slate-400">
                  <li>Workspace lifecycle + isolation</li>
                  <li>Encrypted blob storage + document ingestion</li>
                  <li>Local retrieval, context assembly + privacy scan</li>
                  <li>Hash-chained audit + policy engine</li>
                  <li>
                    Approval gateway (
                    {egressEnabled === null
                      ? "sending status unknown"
                      : egressEnabled
                        ? "sending enabled by administrator"
                        : "sending disabled"}
                    )
                  </li>
                  <li>Task history + encrypted result review</li>
                </ul>
              </div>
            </div>
          </Card>
        </div>

        <Card>
          <div className="flex items-center justify-between border-b border-edge px-4 py-3">
            <h2 className="text-sm font-semibold text-slate-200">Recent workspaces</h2>
            <Link to="/workspaces" className="text-xs text-accent-400 hover:underline">
              Manage workspaces
            </Link>
          </div>
          <div className="p-4">
            {loading ? (
              <Spinner label="Loading workspaces…" />
            ) : error ? (
              <ErrorBanner message={error} />
            ) : workspaces.length === 0 ? (
              <EmptyState
                title="No workspaces yet"
                description="Create a workspace to isolate documents, indexes and disclosure records."
                action={
                  <Link
                    to="/workspaces"
                    className="rounded-lg bg-accent-500 px-3 py-1.5 text-sm font-medium text-surface-950 hover:bg-accent-400"
                  >
                    Create workspace
                  </Link>
                }
              />
            ) : (
              <ul className="divide-y divide-edge">
                {workspaces.slice(0, 5).map((workspace) => (
                  <li key={workspace.id} className="flex items-center justify-between py-2.5">
                    <div className="min-w-0">
                      <p className="truncate text-sm text-slate-200">{workspace.name}</p>
                      <p className="text-xs text-slate-500">
                        Created {formatDate(workspace.created_at)}
                      </p>
                    </div>
                    <Badge tone={workspace.mode === "strict_local" ? "accent" : "warn"}>
                      {modeLabel(workspace.mode)}
                    </Badge>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </Card>
      </div>
    </div>
  );
}
