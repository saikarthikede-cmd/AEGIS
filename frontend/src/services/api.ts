import { getApiToken } from "./token";
import type { ApiErrorBody } from "../types/api";

export const API_BASE: string =
  (import.meta.env.VITE_API_BASE as string | undefined) ??
  "http://127.0.0.1:8765/api/v1";

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

async function parseError(response: Response): Promise<ApiError> {
  let code = "http_error";
  let message = `Request failed with status ${response.status}`;
  try {
    const body = (await response.json()) as Partial<ApiErrorBody>;
    if (body.error?.code) code = body.error.code;
    if (body.error?.message) message = body.error.message;
  } catch {
    // Body was not JSON; keep the generic message.
  }
  return new ApiError(response.status, code, message);
}

export async function apiRequest<T>(
  path: string,
  init: RequestInit = {},
  timeoutMs = 15_000,
): Promise<T> {
  const token = await getApiToken();
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), timeoutMs);

  try {
    const response = await fetch(`${API_BASE}${path}`, {
      ...init,
      signal: controller.signal,
      headers: {
        "Content-Type": "application/json",
        "X-AEGIS-Token": token,
        ...(init.headers ?? {}),
      },
    });

    if (!response.ok) {
      throw await parseError(response);
    }
    if (response.status === 204) {
      return undefined as T;
    }
    return (await response.json()) as T;
  } catch (error) {
    if (error instanceof ApiError) throw error;
    if (error instanceof DOMException && error.name === "AbortError") {
      throw new ApiError(0, "timeout", "The local backend did not respond in time.");
    }
    throw new ApiError(
      0,
      "backend_unreachable",
      "Cannot reach the local AEGIS backend. Is it running?",
    );
  } finally {
    window.clearTimeout(timeout);
  }
}

export async function getHealth(): Promise<import("../types/api").Health> {
  // Health is unauthenticated by design; use plain fetch so startup works
  // before a token is resolved.
  const response = await fetch(`${API_BASE}/health`, {
    headers: { Accept: "application/json" },
  });
  if (!response.ok) throw await parseError(response);
  return (await response.json()) as import("../types/api").Health;
}
