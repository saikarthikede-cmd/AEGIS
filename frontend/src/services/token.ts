/**
 * Resolves the local API token.
 *
 * Priority:
 *  1. `VITE_AEGIS_TOKEN` injected by the dev orchestrator (dev only).
 *  2. Tauri IPC command `get_api_token` (desktop shell, dev builds).
 *
 * The token is never persisted by the frontend and never placed in URLs.
 */

let cachedToken: string | null = null;

export async function getApiToken(): Promise<string> {
  if (cachedToken) return cachedToken;

  const envToken = import.meta.env.VITE_AEGIS_TOKEN as string | undefined;
  if (envToken) {
    cachedToken = envToken;
    return cachedToken;
  }

  try {
    const { invoke } = await import("@tauri-apps/api/core");
    cachedToken = await invoke<string>("get_api_token");
    return cachedToken;
  } catch {
    throw new Error(
      "No AEGIS API token is available. Start the app through the desktop shell or scripts/dev.ps1.",
    );
  }
}

export function clearCachedToken(): void {
  cachedToken = null;
}
