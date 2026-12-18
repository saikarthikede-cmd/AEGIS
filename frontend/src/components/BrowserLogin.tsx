import { useState, type ReactNode, type FormEvent } from "react";
import { setBrowserToken } from "../services/token";

export function BrowserLogin({ children }: { children: ReactNode }) {
  const [ready, setReady] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  if (import.meta.env.VITE_AEGIS_WEB !== "true" || ready) return children;

  async function connect(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const token = String(new FormData(form).get("token") ?? "").trim();
    form.reset();
    if (!token || busy) return;
    setBusy(true);
    setError("");
    try {
      const response = await fetch("/api/v1/workspaces", {
        headers: { "X-AEGIS-Token": token },
        redirect: "error",
        signal: AbortSignal.timeout(10000),
      });
      if (!response.ok) {
        setError(response.status === 401 || response.status === 403
          ? "Token rejected. Get the current token from Docker and try again."
          : "Connection failed. Check the backend and try again.");
        return;
      }
      setBrowserToken(token);
      setReady(true);
    } catch {
      setError("Could not reach the local AEGIS service.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="grid min-h-screen place-items-center bg-slate-950 p-6 text-slate-100">
      <form onSubmit={connect} className="w-full max-w-lg space-y-5 rounded-xl border border-slate-700 bg-slate-900 p-7">
        <h1 className="text-2xl font-semibold">Connect to AEGIS</h1>
        <p className="text-sm text-slate-300">Local Docker development · Use synthetic data only.</p>
        <p className="text-sm">Run this command in your project folder. Keep the token private.</p>
        <code className="block break-all rounded bg-slate-950 p-3 text-sm text-teal-300">docker compose -p aegis exec -T aegis-backend cat /data/secrets/dev_token.txt</code>
        <label className="block">Local API token
          <input name="token" required type="password" autoComplete="off" className="mt-2 w-full rounded border border-slate-600 bg-slate-950 p-3" />
        </label>
        {error && <p role="alert" className="text-red-300">{error}</p>}
        <button disabled={busy} className="w-full rounded bg-teal-300 p-3 font-semibold text-slate-950">{busy ? "Connecting…" : "Connect"}</button>
        <p className="text-sm text-slate-400">The token stays in memory. Reload to disconnect.</p>
      </form>
    </main>
  );
}
