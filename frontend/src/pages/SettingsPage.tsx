import { useEffect, useState } from "react";
import { Badge, Card, PageHeader } from "../components/ui";
import { useHealth } from "../app/HealthContext";
import { API_BASE, apiRequest } from "../services/api";
import { modeLabel } from "../lib/format";
import { sendingStatus } from "../lib/approvalMessages";

interface ProviderStatus {
  egress_enabled: boolean;
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-start justify-between gap-6 border-b border-edge py-2.5 last:border-0">
      <span className="text-sm text-slate-400">{label}</span>
      <span className="text-right font-mono text-xs text-slate-300">{value}</span>
    </div>
  );
}

export function SettingsPage() {
  const { health } = useHealth();
  const [provider, setProvider] = useState<ProviderStatus | null>(null);

  useEffect(() => {
    apiRequest<ProviderStatus>("/providers/groq")
      .then(setProvider)
      .catch(() => setProvider(null));
  }, []);

  return (
    <div>
      <PageHeader
        title="Settings"
        subtitle="Local backend and deployment status. Workspace mode and classification are edited in Workspaces."
      />

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
        <Card className="p-4">
          <div className="mb-2 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-200">Local backend</h2>
            <Badge tone={health ? "accent" : "danger"}>{health ? "Reachable" : "Offline"}</Badge>
          </div>
          <Row label="API base" value={API_BASE} />
          <Row label="Version" value={health?.version ?? "unknown"} />
          <Row label="Operating mode" value={modeLabel(health?.operating_mode)} />
          <Row label="Database" value={health?.checks.database ?? "unknown"} />
          <Row label="Keyring" value={health?.checks.keyring ?? "unknown"} />
          <div className="flex items-center justify-between border-b border-edge py-2.5">
            <span className="text-sm text-slate-400">External sending</span>
            <Badge tone={provider?.egress_enabled ? "warn" : "accent"}>
              {sendingStatus(provider?.egress_enabled).label}
            </Badge>
          </div>
          <div className="border-b border-edge pb-2.5 text-right text-[11px] text-slate-500">
            {sendingStatus(provider?.egress_enabled).description}
          </div>
          <Row
            label="Uptime"
            value={health ? `${Math.floor(health.uptime_seconds)}s` : "unknown"}
          />
        </Card>

        <Card className="p-4">
          <h2 className="mb-2 text-sm font-semibold text-slate-200">Security notes</h2>
          <ul className="space-y-2.5 text-xs leading-relaxed text-slate-400">
            <li>
              The backend binds to <span className="font-mono text-slate-300">127.0.0.1</span> and
              rejects non-loopback Host headers to reduce DNS-rebinding risk.
            </li>
            <li>
              The local API token is generated per installation and wrapped with Windows DPAPI.
              Development builds write a plaintext token for the Vite dev server only.
            </li>
            <li>
              Blob storage uses AES-256-GCM under a per-workspace key. SQLite holds metadata only. Document ingestion, local retrieval, privacy reports, audit review and execution history are available in the desktop UI. Task history records synchronous approved-execution attempts; it is not a live scheduler.
            </li>
            <li>
              Strict Local Mode is the default. External sending stays off unless an administrator
              enables the machine policy switch; when enabled, the gateway still requires a
              matching signed approval bound to the exact payload.
            </li>
            <li>
              Operating-system-wide network enforcement is out of scope for this prototype.
            </li>
          </ul>
        </Card>
      </div>
    </div>
  );
}
