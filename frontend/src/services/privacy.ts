import { API_BASE, ApiError, apiRequest } from "./api";
import { getApiToken } from "./token";
import type { PrivacyReport, SanitizedContent } from "../types/api";

export function scanDocument(
  workspaceId: string,
  documentId: string,
): Promise<PrivacyReport> {
  return apiRequest<PrivacyReport>(
    `/workspaces/${workspaceId}/documents/${documentId}/privacy/scan`,
    { method: "POST" },
  );
}

export function sanitizeDocument(
  workspaceId: string,
  documentId: string,
): Promise<SanitizedContent> {
  return apiRequest<SanitizedContent>(
    `/workspaces/${workspaceId}/documents/${documentId}/privacy/sanitize`,
    { method: "POST" },
  );
}

export function getSanitized(
  workspaceId: string,
  documentId: string,
): Promise<SanitizedContent> {
  return apiRequest<SanitizedContent>(
    `/workspaces/${workspaceId}/documents/${documentId}/privacy/sanitized`,
  );
}

export function getPrivacyReport(
  workspaceId: string,
  documentId: string,
): Promise<PrivacyReport> {
  return apiRequest<PrivacyReport>(
    `/workspaces/${workspaceId}/documents/${documentId}/privacy/report`,
  );
}

/**
 * Download the masked (sanitized) copy of a document as a `.txt` file.
 *
 * The bytes come from the backend's local sanitized derivative — the same text
 * the Privacy Center shows, with `[REDACTED:…]` markers and `[[AEGIS:TOKEN:…]]`
 * values. This is a local export; nothing is transmitted. Uses a real browser
 * download so it behaves identically in the Tauri webview and a plain browser.
 */
export async function downloadMaskedDocument(
  workspaceId: string,
  documentId: string,
): Promise<void> {
  const token = await getApiToken();
  const response = await fetch(
    `${API_BASE}/workspaces/${workspaceId}/documents/${documentId}/privacy/masked-download`,
    { headers: { "X-AEGIS-Token": token } },
  );

  if (!response.ok) {
    let code = "http_error";
    let message = `Download failed with status ${response.status}`;
    try {
      const parsed = (await response.json()) as {
        error?: { code?: string; message?: string };
      };
      if (parsed.error?.code) code = parsed.error.code;
      if (parsed.error?.message) message = parsed.error.message;
    } catch {
      // Non-JSON body; keep the generic message.
    }
    throw new ApiError(response.status, code, message);
  }

  const blob = await response.blob();
  const disposition = response.headers.get("content-disposition") ?? "";
  const match = /filename="([^"]+)"/.exec(disposition);
  const filename = match?.[1] ?? "document.masked.txt";

  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  // Revoke after the browser has had a chance to start the download; revoking
  // synchronously can cancel it in some browsers.
  window.setTimeout(() => URL.revokeObjectURL(url), 10_000);
}
