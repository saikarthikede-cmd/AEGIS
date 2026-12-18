import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ApiError, apiRequest } from "../services/api";
import {
  approveExactPreview,
  createApprovalPreview,
  executeApprovedPreview,
  registerTauriApprovalKey,
  rejectPreview,
} from "../services/approvals";
import type { ApprovalPreview } from "../services/approvals";
import { getBrokeredResult } from "../services/history";
import type { BrokeredResult } from "../services/history";
import type { WorkspaceList } from "../types/api";
import { Badge, Card, ErrorBanner, PageHeader, Spinner } from "../components/ui";
import { denialGuidance, EXECUTION_TIMEOUT_MESSAGE } from "../lib/approvalMessages";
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
  const [preview, setPreview] = useState<ApprovalPreview | null>(null);
  const [stage, setStage] = useState<"pending" | "approved" | "sending" | "attempted">("pending");
  const [result, setResult] = useState<BrokeredResult | null>(null);
  const [credential, setCredential] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [previewErrorCode, setPreviewErrorCode] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const provider = providers.find((item) => item.name === providerName) ?? null;

  function clearReview() {
    setPreview(null);
    setStage("pending");
    setResult(null);
    setPreviewErrorCode(null);
    setNotice(null);
    setError(null);
  }

  const reload = useCallback(async () => {
    setLoading(true);
    clearReview();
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
      // Register the per-process Tauri public key. The private key stays in Rust.
      await registerTauriApprovalKey();
    } catch (cause) {
      const message = cause instanceof Error ? cause.message : "Could not load approval data.";
      // Browser-only development can inspect previews but cannot approve.
      if (message.includes("desktop application")) {
        setError("Approval requires the Tauri desktop app. Preview inspection is available here only for development.");
      } else {
        setError(message);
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
      clearReview();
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
      clearReview();
      const updated = await listProviders();
      setProviders(updated.items);
      setNotice(`${provider.title} key removed from Windows Credential Manager.`);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not remove credential.");
    } finally {
      setBusy(false);
    }
  }

  async function makePreview() {
    if (!workspaceId || !query.trim() || !task.trim()) return;
    setBusy(true);
    clearReview();
    try {
      const result = await createApprovalPreview({
        workspace_id: workspaceId,
        query: query.trim(),
        provider: providerName,
        agent,
        task: task.trim(),
        limit: 8,
        max_tokens: 2048,
        completion_tokens: 4096,
      });
      setPreview(result);
    } catch (cause) {
      if (cause instanceof ApiError) {
        setPreviewErrorCode(cause.code);
      }
      setError(cause instanceof Error ? cause.message : "Could not build a preview.");
    } finally {
      setBusy(false);
    }
  }

  async function approve() {
    if (!preview?.approval_id) return;
    setBusy(true);
    setError(null);
    try {
      await approveExactPreview(preview);
      setStage("approved");
      setNotice(
        preview.egress_enabled
          ? "Approval recorded for this exact payload. Sending is enabled, but the request has not been sent yet. Use Send approved request only after reviewing the payload."
          : "Approval recorded for this exact payload. Sending is disabled; no request was sent.",
      );
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Approval failed.");
    } finally {
      setBusy(false);
    }
  }

  async function execute() {
    if (!preview?.approval_id || stage !== "approved") return;
    setBusy(true);
    setError(null);
    setNotice(null);
    setStage("sending");
    try {
      const execution = await executeApprovedPreview(preview);
      const brokered = await getBrokeredResult(workspaceId, execution.result_id);
      setResult(brokered);
      setNotice(`Provider response received. Validation status: ${brokered.status}. Review it as untrusted output.`);
    } catch (cause) {
      if (cause instanceof ApiError && cause.code === "timeout") {
        setError(EXECUTION_TIMEOUT_MESSAGE);
      } else {
        setError(cause instanceof Error ? cause.message : "Approved request could not be executed.");
      }
    } finally {
      setStage("attempted");
      setBusy(false);
    }
  }

  async function reject() {
    if (!preview) return;
    setBusy(true);
    setError(null);
    try {
      await rejectPreview(preview);
      clearReview();
      setNotice("Preview rejected. No request was sent.");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Rejection failed.");
    } finally {
      setBusy(false);
    }
  }

  const activeWorkspace = workspaces.find((item) => item.id === workspaceId);
  const guidance = denialGuidance(previewErrorCode ?? preview?.policy?.reason);

  return (
    <div>
      <PageHeader
        title="Approval Center"
        subtitle="Prepare and review the exact sanitized payload, then approve it. Sending is switched on in Settings."
        actions={<button disabled={busy || loading} onClick={() => void reload()} className="rounded-lg border border-edge px-3 py-1.5 text-sm text-slate-300 hover:bg-surface-800">Refresh</button>}
      />

      {loading ? <Spinner label="Loading local provider and workspace status…" /> : null}
      {error ? <ErrorBanner message={error} /> : null}
      {guidance ? (
        <div
          role="note"
          className="mb-4 rounded-lg border border-warn-400/30 bg-warn-400/10 px-4 py-3 text-sm text-warn-200"
        >
          <p className="font-medium">{guidance.sentence}</p>
          <p className="mt-1 text-warn-300/90">{guidance.nextStep}</p>
          {guidance.linkPath ? (
            <Link
              to={guidance.linkPath}
              className="mt-1 inline-block text-xs font-medium text-accent-400 hover:underline"
            >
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
                  disabled={busy}
                  value={providerName}
                  onChange={(event) => { setProviderName(event.target.value); clearReview(); }}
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
                {provider?.egress_enabled
                  ? "Sending is on"
                  : "Sending is off — no network requests"}
              </Badge>
            </div>
            {provider?.data_warning ? (
              <p className="mt-2 text-[11px] text-warn-400">{provider.data_warning}</p>
            ) : null}
            <div className="mt-3 border-t border-edge pt-3">
              {provider?.configured ? (
                <div className="flex items-center justify-between gap-3">
                  <p className="text-sm text-slate-400">Key stored in Windows Credential Manager.</p>
                  <button disabled={busy} onClick={() => void removeCredential()} className="rounded-lg border border-danger-400/40 px-3 py-1.5 text-xs text-danger-300 disabled:opacity-50">Remove key</button>
                </div>
              ) : (
                <div>
                  <label className="mb-2 block text-xs text-slate-400" htmlFor="provider-key">{provider?.title ?? "Provider"} API key (stored locally, never sent until approved)</label>
                  <div className="flex gap-2">
                    <input id="provider-key" type="password" autoComplete="new-password" disabled={busy} value={credential} onChange={(event) => setCredential(event.target.value)} placeholder="Enter a newly rotated key" className={inputClass} />
                    <button disabled={busy || !credential.trim()} onClick={() => void saveCredential()} className="shrink-0 rounded-lg bg-accent-500 px-3 py-1.5 text-sm font-medium text-surface-950 disabled:opacity-50">Store securely</button>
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
                <select disabled={busy} value={workspaceId} onChange={(event) => { setWorkspaceId(event.target.value); clearReview(); }} className={`${inputClass} mt-1`}>
                  {workspaces.map((item) => <option key={item.id} value={item.id}>{item.name} · {item.classification} · {item.mode}</option>)}
                </select>
              </label>
              <label className="block text-xs text-slate-400">Agent
                <select disabled={busy} value={agent} onChange={(event) => { setAgent(event.target.value as typeof agent); clearReview(); }} className={`${inputClass} mt-1`}>
                  <option value="architecture_analysis">Architecture &amp; Technical Analysis</option>
                  <option value="security_analysis">Security Analysis</option>
                </select>
              </label>
              <label className="block text-xs text-slate-400 md:col-span-2">Task purpose
                <input disabled={busy} value={task} onChange={(event) => { setTask(event.target.value); clearReview(); }} maxLength={120} className={`${inputClass} mt-1`} />
              </label>
              <label className="block text-xs text-slate-400 md:col-span-2">Question
                <textarea disabled={busy} value={query} onChange={(event) => { setQuery(event.target.value); clearReview(); }} rows={3} maxLength={8000} placeholder="What should the selected agent analyze?" className={`${inputClass} mt-1`} />
              </label>
            </div>
            {activeWorkspace ? <p className="mt-2 text-[11px] text-slate-500">Current policy context: {activeWorkspace.classification} · {activeWorkspace.mode}</p> : null}
            <button disabled={busy || !workspaceId || !query.trim() || !task.trim()} onClick={() => void makePreview()} className="mt-4 rounded-lg bg-accent-500 px-3 py-1.5 text-sm font-medium text-surface-950 disabled:opacity-50">{busy ? "Working…" : "Build sanitized preview"}</button>
          </Card>

          {preview ? (
            <Card className="p-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <h2 className="text-sm font-semibold text-slate-200">Exact outbound request preview</h2>
                  <p className="mt-1 font-mono text-[11px] text-slate-500">SHA-256: {preview.payload_hash}</p>
                </div>
                <Badge tone={preview.policy.allowed ? "accent" : "danger"}>{preview.policy.decision}: {preview.policy.reason}</Badge>
              </div>
              <div className="mt-3 grid gap-2 text-xs text-slate-400 sm:grid-cols-2">
                <p>Provider/model: {preview.provider} / {preview.model}</p>
                <p>Agent/task: {preview.agent} / {preview.task}</p>
                <p>Policy version: {preview.policy.policy_version}</p>
                <p>Approval expires: {preview.expires_at ?? "not approvable"}</p>
              </div>
              <pre className="mt-4 max-h-[28rem] overflow-auto whitespace-pre-wrap break-words rounded-lg border border-edge bg-surface-950 p-4 font-mono text-xs text-slate-200">{preview.payload}</pre>
              <div className="mt-3">
                <h3 className="text-xs font-semibold text-slate-300">Source references</h3>
                <ul className="mt-1 space-y-1 text-[11px] text-slate-500">
                  {preview.source_refs.map((source, index) => <li key={`${String(source.chunk_id)}-${index}`}>{String(source.filename)} · {String(source.chunk_id)} · chars {String(source.char_start)}–{String(source.char_end)}</li>)}
                </ul>
              </div>
              {stage === "sending" ? (
                <div className="mt-3 text-xs text-warn-300">
                  <Spinner label="Sending approved request… Do not close AEGIS." />
                </div>
              ) : null}
              <div className="mt-4 flex flex-wrap gap-2">
                <button disabled={busy || stage !== "pending" || !preview.approval_required || !preview.approval_id || !preview.challenge_b64} onClick={() => void approve()} className="rounded-lg bg-accent-500 px-3 py-1.5 text-sm font-medium text-surface-950 disabled:cursor-not-allowed disabled:opacity-40">Approve this exact payload</button>
                <button disabled={busy || stage !== "pending" || !preview.approval_id} onClick={() => void reject()} className="rounded-lg border border-danger-400/40 px-3 py-1.5 text-sm text-danger-300 disabled:opacity-40">Reject</button>
                <button disabled={busy || !preview.egress_enabled || stage !== "approved"} onClick={() => void execute()} className="rounded-lg border border-warn-400/40 px-3 py-1.5 text-sm text-warn-300 disabled:cursor-not-allowed disabled:opacity-40">{stage === "sending" ? "Sending…" : "Send approved request"}</button>
              </div>
              <p className="mt-3 rounded-lg border border-warn-400/30 bg-warn-400/10 px-3 py-2 text-xs text-warn-300">
                {stage === "attempted"
                  ? "Build and approve a new preview before sending another request."
                  : preview.egress_enabled
                  ? "Sending is on. Only send after reviewing the exact payload and explicit approval."
                  : "Approval records consent for this exact payload only. Sending is off; no request will be sent."}
              </p>
              {result ? (
                <div className="mt-4 rounded-lg border border-edge bg-surface-950 p-4">
                  <div className="flex items-center justify-between gap-3">
                    <h3 className="text-sm font-semibold text-slate-200">Provider result (untrusted)</h3>
                    <Badge tone={result.status === "suggested" ? "warn" : "danger"}>{result.status}</Badge>
                  </div>
                  <p className="mt-1 text-[11px] text-slate-500">Review all claims against local sources. This output is not verified and no code or instructions were executed.</p>
                  {result.leak_categories.length || result.injection_signals.length ? (
                    <div className="mt-3 rounded border border-danger-400/30 bg-danger-400/10 p-2 text-xs text-danger-300">
                      Flags: {[...result.leak_categories, ...result.injection_signals].join(", ")}
                    </div>
                  ) : null}
                  <pre className="mt-3 max-h-96 overflow-auto whitespace-pre-wrap break-words text-xs text-slate-200">{result.text}</pre>
                  <p className="mt-2 text-[11px] text-slate-500">Result ID: {result.result_id} · payload {result.payload_hash}</p>
                </div>
              ) : null}
            </Card>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
