/**
 * Resolves the local API token.
 *
 * Priority:
 *  1. `VITE_AEGIS_TOKEN` injected by the dev orchestrator (dev only).
 *  2. Tauri IPC command `get_api_token` (desktop shell).
 *
 * In packaged builds the shell starts the backend sidecar and only exposes the
 * token after an authenticated readiness check, so the webview may mount before
 * the token is available. We therefore retry the IPC call briefly. The token is
 * never persisted by the frontend and never placed in URLs.
 */

import { invoke } from "@tauri-apps/api/core";

let cachedToken: string | null = null;

async function fetchTokenFromShell(): Promise<string> {
  let lastError: unknown;
  // The shell starts the backend sidecar and only exposes the token after an
  // authenticated readiness check (up to ~20s). Retry across that window so a
  // slow first launch does not surface a spurious "no token" error.
  for (let attempt = 0; attempt < 120; attempt += 1) {
    try {
      return await invoke<string>("get_api_token");
    } catch (error) {
      lastError = error;
      await new Promise((resolve) => setTimeout(resolve, 250));
    }
  }
  throw lastError instanceof Error ? lastError : new Error("AEGIS API token unavailable");
}

export function setBrowserToken(token: string): void {
  if (import.meta.env.VITE_AEGIS_WEB === "true") cachedToken = token;
}

export async function getApiToken(): Promise<string> {
  if (cachedToken) return cachedToken;

  const envToken = import.meta.env.DEV ? import.meta.env.VITE_AEGIS_TOKEN : undefined;
  if (envToken) {
    cachedToken = envToken;
    return cachedToken;
  }

  try {
    cachedToken = await fetchTokenFromShell();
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
