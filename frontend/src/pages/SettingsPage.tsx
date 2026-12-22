import { useCallback, useEffect, useState } from "react";
import { Badge, Card, ErrorBanner, PageHeader, Spinner } from "../components/ui";
import { useHealth } from "../app/HealthContext";
import { API_BASE } from "../services/api";
import { disableEgress, enableEgress, getEgressStatus } from "../services/egress";
import type { EgressStatus } from "../services/egress";
import {
  deleteProviderCredential,
  listProviders,
  recogniseKey,
  setProviderCredential,
  setProviderModel,
} from "../services/providers";
import type { ProviderInfo } from "../services/providers";
import {
  addCompanyTerms,
  importCompanyTerms,
  listCompanyTerms,
  removeCompanyTerms,
} from "../services/companyTerms";
import { modeLabel } from "../lib/format";

const inputClass =
  "w-full rounded-lg border border-edge bg-surface-950 px-3 py-2 text-sm text-slate-200 outline-none placeholder:text-slate-600 focus:border-accent-500/60";

const SKIP_REASON_LABELS: Record<string, string> = {
  blank: "blank line",
  duplicate: "already in the list",
  too_long: "too long",
};

function formatSkips(skipReasons: Record<string, number>): string {
  const parts = Object.entries(skipReasons)
    .filter(([, count]) => count > 0)
    .map(([reason, count]) => `${count} ${SKIP_REASON_LABELS[reason] ?? reason}`);
  return parts.join(", ");
}

function describeSkips(result: { skipped: number; skip_reasons: Record<string, number> }): string {
  if (result.skipped <= 0) return "";
  const detail = formatSkips(result.skip_reasons);
  return detail
    ? `Skipped ${result.skipped} line(s): ${detail}.`
    : `Skipped ${result.skipped} line(s).`;
}

function describeImport(result: {
  added: number;
  skipped: number;
  skip_reasons: Record<string, number>;
  approvals_cancelled: number;
}): string {
  const parts: string[] = [`Added ${result.added} word(s).`];
  if (result.skipped > 0) parts.push(describeSkips(result));
  if (result.approvals_cancelled > 0) {
    parts.push(
      `Pending approvals cancelled: ${result.approvals_cancelled} (the list changed).`,
    );
  }
  return parts.join(" ");
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-start justify-between gap-6 border-b border-edge py-2.5 last:border-0">
      <span className="text-sm text-slate-400">{label}</span>
      <span className="text-right font-mono text-xs text-slate-300">{value}</span>
    </div>
  );
}

function ProviderCard({
  provider,
  busy,
  onChanged,
  onError,
  onNotice,
}: {
  provider: ProviderInfo;
  busy: boolean;
  onChanged: () => Promise<void>;
  onError: (message: string | null) => void;
  onNotice: (message: string | null) => void;
}) {
  const [key, setKey] = useState("");
  const [model, setModel] = useState(provider.model);
  const [applying, setApplying] = useState(false);

  useEffect(() => setModel(provider.model), [provider.model]);

  async function store() {
    if (!key.trim()) return;
    setApplying(true);
    onError(null);
    onNotice(null);
    try {
      await setProviderCredential(provider.name, key.trim());
      setKey("");
      onNotice(`${provider.title} key stored in Windows Credential Manager.`);
      await onChanged();
    } catch (cause) {
      onError(cause instanceof Error ? cause.message : "Could not store the key.");
    } finally {
      setApplying(false);
    }
  }

  async function remove() {
    setApplying(true);
    onError(null);
    onNotice(null);
    try {
      await deleteProviderCredential(provider.name);
      onNotice(`${provider.title} key removed.`);
      await onChanged();
    } catch (cause) {
      onError(cause instanceof Error ? cause.message : "Could not remove the key.");
    } finally {
      setApplying(false);
    }
  }

  async function saveModel() {
    setApplying(true);
    onError(null);
    onNotice(null);
    try {
      await setProviderModel(provider.name, model.trim());
      onNotice(`${provider.title} model set to ${model.trim()}.`);
      await onChanged();
    } catch (cause) {
      onError(cause instanceof Error ? cause.message : "Could not save the model.");
    } finally {
      setApplying(false);
    }
  }

  return (
    <Card className="p-4">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h3 className="text-sm font-semibold text-slate-200">{provider.title}</h3>
          <p className="mt-0.5 text-[11px] text-slate-500">{provider.endpoint}</p>
        </div>
        <Badge tone={provider.configured ? "accent" : "neutral"}>
          {provider.configured ? "Key stored" : "No key"}
        </Badge>
      </div>
      <p className="mt-2 text-[11px] text-warn-400">{provider.data_warning}</p>
      <div className="mt-3 border-t border-edge pt-3">
        {provider.configured ? (
          <div className="flex items-center justify-between gap-3">
            <p className="text-xs text-slate-400">Key stored in Windows Credential Manager.</p>
            <button
              disabled={busy || applying}
              onClick={() => void remove()}
              className="rounded-lg border border-danger-400/40 px-3 py-1.5 text-xs text-danger-300 disabled:opacity-50"
            >
              Remove key
            </button>
          </div>
        ) : (
          <label className="block text-xs text-slate-400">
            API key (stored locally, never shown again)
            <div className="mt-1 flex gap-2">
              <input
                type="password"
                autoComplete="new-password"
                value={key}
                onChange={(event) => setKey(event.target.value)}
                placeholder={`Looks like it starts with ${provider.key_prefixes[0]}`}
                className={inputClass}
              />
              <button
                disabled={busy || applying || !key.trim()}
                onClick={() => void store()}
                className="shrink-0 rounded-lg bg-accent-500 px-3 py-1.5 text-sm font-medium text-surface-950 disabled:opacity-50"
              >
                Store securely
              </button>
            </div>
          </label>
        )}
        <label className="mt-3 block text-xs text-slate-400">
          Model
          <div className="mt-1 flex gap-2">
            <input
              value={model}
              onChange={(event) => setModel(event.target.value)}
              className={inputClass}
            />
            <button
              disabled={busy || applying || !model.trim() || model.trim() === provider.model}
              onClick={() => void saveModel()}
              className="shrink-0 rounded-lg border border-edge px-3 py-1.5 text-sm text-slate-300 hover:bg-surface-800 disabled:opacity-50"
            >
              Save model
            </button>
          </div>
        </label>
      </div>
    </Card>
  );
}

export function SettingsPage() {
  const { health } = useHealth();
  const [egress, setEgress] = useState<EgressStatus | null>(null);
  const [providers, setProviders] = useState<ProviderInfo[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [keyHint, setKeyHint] = useState<string | null>(null);
  const [recogniseInput, setRecogniseInput] = useState("");
  const [companyTerms, setCompanyTerms] = useState<string[]>([]);
  const [companyTermsLimit, setCompanyTermsLimit] = useState(5000);
  const [companyImportNotice, setCompanyImportNotice] = useState<string | null>(null);
  const [newTerm, setNewTerm] = useState("");
  const [importText, setImportText] = useState("");

  const reload = useCallback(async () => {
    setLoading(true);
    try {
      const [status, providerList, terms] = await Promise.all([
        getEgressStatus(),
        listProviders(),
        listCompanyTerms(),
      ]);
      setEgress(status);
      setProviders(providerList.items);
      setCompanyTerms(terms.terms);
      setCompanyTermsLimit(terms.limit);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not load settings.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void reload();
  }, [reload]);

  async function addTerm() {
    const term = newTerm.trim();
    if (!term) return;
    setError(null);
    setCompanyImportNotice(null);
    try {
      const updated = await addCompanyTerms([term]);
      setCompanyTerms(updated.terms);
      setNewTerm("");
      if (updated.skipped > 0) {
        setCompanyImportNotice(describeSkips(updated));
      } else if (updated.approvals_cancelled > 0) {
        setCompanyImportNotice(
          `Pending approvals cancelled: ${updated.approvals_cancelled}.`,
        );
      }
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not add the term.");
    }
  }

  async function removeTerm(term: string) {
    setError(null);
    setCompanyImportNotice(null);
    try {
      const updated = await removeCompanyTerms([term]);
      setCompanyTerms(updated.terms);
      if (updated.approvals_cancelled > 0) {
        setCompanyImportNotice(
          `Pending approvals cancelled: ${updated.approvals_cancelled}.`,
        );
      }
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not remove the term.");
    }
  }

  async function importTerms() {
    if (!importText.trim()) return;
    setError(null);
    setCompanyImportNotice(null);
    try {
      const updated = await importCompanyTerms(importText);
      setCompanyTerms(updated.terms);
      setImportText("");
      setCompanyImportNotice(describeImport(updated));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not import the list.");
    }
  }

  function onImportFile(event: React.ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (!file) return;
    void file.text().then(setImportText);
  }

  async function toggleSending() {
    if (!egress) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const next = egress.enabled ? await disableEgress() : await enableEgress();
      setEgress(next);
      setNotice(next.enabled ? "External sending is now on." : "External sending is now off.");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not change the sending setting.");
    } finally {
      setBusy(false);
    }
  }

  async function recognise() {
    setKeyHint(null);
    setError(null);
    if (!recogniseInput.trim()) return;
    try {
      const result = await recogniseKey(recogniseInput.trim());
      if (result.unsupported) {
        setKeyHint(`This looks like an ${result.unsupported} key, which is not supported yet.`);
      } else if (result.provider) {
        setKeyHint(`This looks like a ${result.provider} key. Choose it below to confirm.`);
      } else {
        setKeyHint("Unknown key format. Choose the provider yourself.");
      }
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not identify the key.");
    }
  }

  return (
    <div>
      <PageHeader
        title="Settings"
        subtitle="Sending and provider setup. Workspace mode and classification are edited in Workspaces."
      />

      {error ? <ErrorBanner message={error} /> : null}
      {notice ? (
        <div
          role="status"
          className="mb-4 rounded-lg border border-accent-500/30 bg-accent-500/10 px-4 py-3 text-sm text-accent-300"
        >
          {notice}
        </div>
      ) : null}

      {loading ? (
        <Spinner label="Loading settings…" />
      ) : (
        <div className="space-y-5">
          <Card className="p-4">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div>
                <h2 className="text-sm font-semibold text-slate-200">External sending</h2>
                <p className="mt-1 text-xs text-slate-500">
                  Any user of this app can switch sending on or off. When on, each request still
                  needs your explicit approval for the exact payload.
                </p>
                <p className="mt-1 text-[11px] text-warn-400">
                  Test build: use made-up data only.
                </p>
              </div>
              <Badge tone={egress?.enabled ? "warn" : "accent"}>
                {egress?.enabled ? "Sending is on" : "Sending is off"}
              </Badge>
            </div>
            <button
              disabled={busy || !egress}
              onClick={() => void toggleSending()}
              className={`mt-3 rounded-lg px-3 py-1.5 text-sm font-medium disabled:opacity-50 ${
                egress?.enabled
                  ? "border border-danger-400/40 text-danger-300 hover:bg-danger-400/10"
                  : "bg-accent-500 text-surface-950 hover:bg-accent-400"
              }`}
            >
              {busy
                ? "Working…"
                : egress?.enabled
                  ? "Turn sending off"
                  : "Turn sending on (confirm in the native box)"}
            </button>
          </Card>

          <Card className="p-4">
            <h2 className="text-sm font-semibold text-slate-200">Recognise a key</h2>
            <p className="mt-1 text-xs text-slate-500">
              Paste a key to see which provider it likely belongs to. The key is never sent to a
              provider to find out.
            </p>
            <div className="mt-2 flex gap-2">
              <input
                type="password"
                autoComplete="off"
                value={recogniseInput}
                onChange={(event) => setRecogniseInput(event.target.value)}
                placeholder="Paste a key to identify it"
                className={inputClass}
              />
              <button
                disabled={!recogniseInput.trim()}
                onClick={() => void recognise()}
                className="shrink-0 rounded-lg border border-edge px-3 py-1.5 text-sm text-slate-300 hover:bg-surface-800 disabled:opacity-50"
              >
                Identify
              </button>
            </div>
            {keyHint ? <p className="mt-2 text-xs text-accent-300">{keyHint}</p> : null}
          </Card>

          <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
            {providers.map((provider) => (
              <ProviderCard
                key={provider.name}
                provider={provider}
                busy={busy}
                onChanged={reload}
                onError={setError}
                onNotice={setNotice}
              />
            ))}
          </div>

          <Card className="p-4">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div>
                <h2 className="text-sm font-semibold text-slate-200">Company words</h2>
                <p className="mt-1 text-xs text-slate-500">
                  Client and project names to mask everywhere. Stored encrypted on this PC and never
                  sent anywhere.
                </p>
              </div>
              <Badge tone="accent">
                {companyTerms.length} / {companyTermsLimit}
              </Badge>
            </div>

            <div className="mt-3 flex gap-2">
              <input
                type="text"
                value={newTerm}
                onChange={(event) => setNewTerm(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === "Enter") void addTerm();
                }}
                placeholder="Add a company or project name"
                aria-label="New company word"
                className={inputClass}
              />
              <button
                onClick={() => void addTerm()}
                disabled={!newTerm.trim()}
                className="shrink-0 rounded-lg border border-edge px-3 py-1.5 text-sm text-slate-300 hover:bg-surface-800 disabled:opacity-50"
              >
                Add
              </button>
            </div>

            {companyTerms.length > 0 ? (
              <ul className="mt-3 flex flex-wrap gap-2">
                {companyTerms.map((term) => (
                  <li
                    key={term}
                    className="flex items-center gap-2 rounded-full border border-edge bg-surface-900 px-3 py-1 text-xs text-slate-300"
                  >
                    <span>{term}</span>
                    <button
                      onClick={() => void removeTerm(term)}
                      aria-label={`Remove ${term}`}
                      className="text-slate-500 hover:text-warn-300"
                    >
                      ×
                    </button>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="mt-3 text-xs text-slate-500">No company words yet.</p>
            )}

            <div className="mt-4">
              <label className="mb-1 block text-xs text-slate-400" htmlFor="company-import">
                Paste a list (one per line) or import a .txt file
              </label>
              <textarea
                id="company-import"
                value={importText}
                onChange={(event) => setImportText(event.target.value)}
                rows={3}
                className={inputClass}
                placeholder={"Acme Corp\nProject Kestrel"}
              />
              <div className="mt-2 flex flex-wrap items-center gap-2">
                <button
                  onClick={() => void importTerms()}
                  disabled={!importText.trim()}
                  className="rounded-lg border border-edge px-3 py-1.5 text-sm text-slate-300 hover:bg-surface-800 disabled:opacity-50"
                >
                  Import list
                </button>
                <input
                  type="file"
                  accept=".txt,text/plain"
                  onChange={onImportFile}
                  aria-label="Import company words from a text file"
                  className="text-xs text-slate-400"
                />
              </div>
              {companyImportNotice ? (
                <p role="status" className="mt-2 text-xs text-accent-300">
                  {companyImportNotice}
                </p>
              ) : null}
            </div>
          </Card>

          <Card className="p-4">
            <h2 className="text-sm font-semibold text-slate-200">About this build</h2>
            <Row label="API base" value={API_BASE} />
            <Row label="Version" value={health?.version ?? "unknown"} />
            <Row label="Build commit" value={health?.commit ?? "unknown"} />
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
                The backend binds to <span className="font-mono text-slate-300">127.0.0.1</span>{" "}
                and rejects non-loopback Host headers to reduce DNS-rebinding risk.
              </li>
              <li>
                The local API token is generated per installation and wrapped with Windows DPAPI.
                Development builds write a plaintext token for the Vite dev server only.
              </li>
              <li>
                Blob storage uses AES-256-GCM under a per-workspace key. SQLite holds metadata only.
              </li>
              <li>
                External sending is off by default. Any user can switch it on here after a native
                confirmation; the gateway still requires a matching signed approval bound to the
                exact payload. A company-wide lock is planned for a later release.
              </li>
              <li>Operating-system-wide network enforcement is out of scope for this prototype.</li>
            </ul>
          </Card>
        </div>
      )}
    </div>
  );
}
