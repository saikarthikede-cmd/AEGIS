import { Badge, Card, PageHeader } from "../components/ui";
import { useHealth } from "../app/HealthContext";
import { API_BASE } from "../services/api";
import { modeLabel } from "../lib/format";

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

  return (
    <div>
      <PageHeader
        title="Settings"
        subtitle="Read-only foundation settings. Editing is introduced with the policy engine."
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
              Blob storage uses AES-256-GCM under a per-workspace key. SQLite holds metadata only;
              document ingestion is not implemented yet.
            </li>
            <li>
              Strict Local Mode is the default. No external provider integration exists yet; the
              gateway arrives in Phase 6 with mandatory approval binding.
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
