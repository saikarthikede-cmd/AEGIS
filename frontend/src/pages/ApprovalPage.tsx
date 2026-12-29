import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ApiError, apiRequest } from "../services/api";
import { registerTauriApprovalKey } from "../services/approvals";
import type { WorkspaceList } from "../types/api";
import { Badge, Card, ErrorBanner, PageHeader, Spinner } from "../components/ui";
import { NameDetectionBanner } from "../components/NameDetectionBanner";
import { ReviewPanel } from "../components/ReviewPanel";
import { useReviewSession } from "../hooks/useReviewSession";
import { denialGuidance } from "../lib/approvalMessages";
import { listProviders, deleteProviderCredential, setProviderCredential } from "../services/providers";
import type { ProviderInfo } from "../services/providers";

const inputClass =
  "w-full rounded-lg border border-edge bg-surface-950 px-3 py-2 text-sm text-slate-200 outline-none focus:border-accent-500/60";

export function ApprovalPage() {
  const [workspaces, setWorkspaces] = useState<WorkspaceList["items"]>([]);
  const [workspaceId, setWorkspaceId] = useState("");
  const [providers, setProviders] = useState<ProviderInfo[]>([]);
  const [providerName, setProviderName] = useState("groq");
  const [loading, setLoading] = useState(true);
  const [query, setQuery] = useState("");
  const [task, setTask] = useState("architecture and security review");
  const [agent, setAgent] = useState<"architecture_analysis" | "security_analysis">(
    "architecture_analysis",
  );
  const [credential, setCredential] = useState("");
  const [pageError, setPageError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const session = useReviewSession({
    workspaceId,
    query,
    task,
    agent,
    provider: providerName,
  });
  const { preview, busy: reviewBusy, error, notice, setError, setNotice, clearMasks } = session;
  const busyAll = busy || reviewBusy;

  const provider = providers.find((item) => item.name === providerName) ?? null;
  const activeWorkspace = workspaces.find((item) => item.id === workspaceId);
  const guidance = denialGuidance(session.errorCode ?? preview?.policy?.reason);

  const reload = useCallback(async () => {
    setLoading(true);
    try {
      const [workspaceResult, providerList] = await Promise.all([
        apiRequest<WorkspaceList>("/workspaces"),
        listProviders(),
      ]);
      setWorkspaces(workspaceResult.items);
      setProviders(providerList.items);
      setProviderName((current) =>
        providerList.items.some((item) => item.name === current)
          ? current
          : providerList.items[0]?.name ?? "groq",
      );
      setWorkspaceId((current) =>
        workspaceResult.items.some((item) => item.id === current)
          ? current
          : workspaceResult.items[0]?.id || "",
      );
      await registerTauriApprovalKey();
    } catch (cause) {
      const message = cause instanceof Error ? cause.message : "Could not load approval data.";
      if (message.includes("desktop application")) {
        setPageError("Approval requires the Tauri desktop app. Preview inspection is available here only for development.");
      } else {
        setPageError(message);
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void reload();
  }, [reload]);

  async function saveCredential() {
    if (!credential.trim() || !provider) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await setProviderCredential(provider.name, credential.trim());
      session.reset();
      setCredential("");
      setNotice(`${provider.title} key stored in Windows Credential Manager. It will not be shown again.`);
      const updated = await listProviders();
      setProviders(updated.items);
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : "Could not store provider credential.");
    } finally {
      setBusy(false);
    }
  }

  async function removeCredential() {
    if (!provider) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await deleteProviderCredential(provider.name);
      session.reset();
      const updated = await listProviders();
      setProviders(updated.items);
      setNotice(`${provider.title} key removed from Windows Credential Manager.`);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not remove credential.");
    } finally {
      setBusy(false);
    }
  }

  function changeWorkspace(id: string) {
    if (session.extraMasks.length > 0) clearMasks("you changed the workspace");
    setWorkspaceId(id);
    session.reset();
  }

  function changeQuestion(value: string) {
    if (session.extraMasks.length > 0) clearMasks("you changed the question");
    setQuery(value);
    session.reset();
  }

  function changeTask(value: string) {
    if (session.extraMasks.length > 0) clearMasks("you changed the task purpose");
    setTask(value);
    session.reset();
  }

  function changeAgent(value: "architecture_analysis" | "security_analysis") {
    if (session.extraMasks.length > 0) clearMasks("you changed the agent");
    setAgent(value);
    session.reset();
  }

  function changeProvider(value: string) {
    if (session.extraMasks.length > 0) clearMasks("you changed the provider");
    setProviderName(value);
    session.reset();
  }

  return (
    <div>
      <PageHeader
        title="Approval Center"
        subtitle="Prepare and review the exact sanitized payload, then approve it. Sending is switched on in Settings."
        actions={<button disabled={busyAll || loading} onClick={() => void reload()} className="rounded-lg border border-edge px-3 py-1.5 text-sm text-slate-300 hover:bg-surface-800">Refresh</button>}
      />

      {loading ? <Spinner label="Loading local provider and workspace status…" /> : null}
      {pageError ? <ErrorBanner message={pageError} /> : null}
      <NameDetectionBanner />
      {error ? <ErrorBanner message={error} /> : null}
      {guidance ? (
        <div
          role="note"
          className="mb-4 rounded-lg border border-warn-400/30 bg-warn-400/10 px-4 py-3 text-sm text-warn-200"
        >
          <p className="font-medium">{guidance.sentence}</p>
          <p className="mt-1 text-warn-300/90">{guidance.nextStep}</p>
          {guidance.linkPath ? (
            <Link to={guidance.linkPath} className="mt-1 inline-block text-xs font-medium text-accent-400 hover:underline">
              {guidance.linkLabel ?? "Open"}
            </Link>
          ) : null}
        </div>
      ) : null}
      {notice ? <div role="status" className="mb-4 rounded-lg border border-accent-500/30 bg-accent-500/10 px-4 py-3 text-sm text-accent-300">{notice}</div> : null}

      {!loading ? (
        <div className="space-y-5">
          <Card className="p-4">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div>
                <label className="block text-xs text-slate-400" htmlFor="provider-select">
                  Provider
                </label>
                <select
                  id="provider-select"
                  disabled={busyAll}
                  value={providerName}
                  onChange={(event) => changeProvider(event.target.value)}
                  className={`${inputClass} mt-1`}
                >
                  {providers.map((item) => (
                    <option key={item.name} value={item.name}>
                      {item.title}
                    </option>
                  ))}
                </select>
                <p className="mt-1 text-xs text-slate-500">{provider?.endpoint} · {provider?.model}</p>
              </div>
              <Badge tone={provider?.egress_enabled ? "warn" : "accent"}>
                {provider?.egress_enabled ? "Sending is on" : "Sending is off — no network requests"}
              </Badge>
            </div>
            {provider?.data_warning ? (
              <p className="mt-2 text-[11px] text-warn-400">{provider.data_warning}</p>
            ) : null}
            <div className="mt-3 border-t border-edge pt-3">
              {provider?.configured ? (
                <div className="flex items-center justify-between gap-3">
                  <p className="text-sm text-slate-400">Key stored in Windows Credential Manager.</p>
                  <button disabled={busyAll} onClick={() => void removeCredential()} className="rounded-lg border border-danger-400/40 px-3 py-1.5 text-xs text-danger-300 disabled:opacity-50">Remove key</button>
                </div>
              ) : (
                <div>
                  <label className="mb-2 block text-xs text-slate-400" htmlFor="provider-key">{provider?.title ?? "Provider"} API key (stored locally, never sent until approved)</label>
                  <div className="flex gap-2">
                    <input id="provider-key" type="password" autoComplete="new-password" disabled={busyAll} value={credential} onChange={(event) => setCredential(event.target.value)} placeholder="Enter a newly rotated key" className={inputClass} />
                    <button disabled={busyAll || !credential.trim()} onClick={() => void saveCredential()} className="shrink-0 rounded-lg bg-accent-500 px-3 py-1.5 text-sm font-medium text-surface-950 disabled:opacity-50">Store securely</button>
                  </div>
                  <p className="mt-2 text-[11px] text-warn-400">If a key was pasted into a chat or committed, revoke it first. Never paste secrets into source files.</p>
                </div>
              )}
            </div>
          </Card>

          <Card className="p-4">
            <h2 className="text-sm font-semibold text-slate-200">Prepare a local preview</h2>
            <p className="mt-1 text-xs text-slate-500">Preview creation runs local retrieval and sanitization. It never contacts the provider.</p>
            <div className="mt-4 grid gap-3 md:grid-cols-2">
              <label className="block text-xs text-slate-400">Workspace
                <select disabled={busyAll} value={workspaceId} onChange={(event) => changeWorkspace(event.target.value)} className={`${inputClass} mt-1`}>
                  {workspaces.map((item) => <option key={item.id} value={item.id}>{item.name} · {item.classification} · {item.mode}</option>)}
                </select>
              </label>
              <label className="block text-xs text-slate-400">Agent
                <select disabled={busyAll} value={agent} onChange={(event) => changeAgent(event.target.value as typeof agent)} className={`${inputClass} mt-1`}>
                  <option value="architecture_analysis">Architecture &amp; Technical Analysis</option>
                  <option value="security_analysis">Security Analysis</option>
                </select>
              </label>
              <label className="block text-xs text-slate-400 md:col-span-2">Task purpose
                <input disabled={busyAll} value={task} onChange={(event) => changeTask(event.target.value)} maxLength={120} className={`${inputClass} mt-1`} />
              </label>
              <label className="block text-xs text-slate-400 md:col-span-2">Question
                <textarea disabled={busyAll} value={query} onChange={(event) => changeQuestion(event.target.value)} rows={3} maxLength={8000} placeholder="What should the selected agent analyze?" className={`${inputClass} mt-1`} />
              </label>
            </div>
            {activeWorkspace ? <p className="mt-2 text-[11px] text-slate-500">Current policy context: {activeWorkspace.classification} · {activeWorkspace.mode}</p> : null}
            {session.extraMasks.length ? (
              <p className="mt-2 text-[11px] text-slate-500">Hidden items for this preview: {session.extraMasks.length}.</p>
            ) : null}
            <button disabled={busyAll || !workspaceId || !query.trim() || !task.trim()} onClick={() => void session.build()} className="mt-4 rounded-lg bg-accent-500 px-3 py-1.5 text-sm font-medium text-surface-950 disabled:opacity-50">{reviewBusy ? "Working…" : preview ? "Rebuild sanitized preview" : "Build sanitized preview"}</button>
          </Card>

          {preview ? (
            <Card className="p-4">
              <h2 className="text-sm font-semibold text-slate-200">Exact outbound request preview</h2>
              <ReviewPanel session={session} canSend={Boolean(preview.egress_enabled)} />
            </Card>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
