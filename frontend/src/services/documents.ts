import { API_BASE, ApiError, apiRequest } from "./api";
import { getApiToken } from "./token";
import type {
  ChunkList,
  DocumentList,
  DocumentSummary,
  ExtractedContent,
} from "../types/api";

export function listDocuments(workspaceId: string): Promise<DocumentList> {
  return apiRequest<DocumentList>(`/workspaces/${workspaceId}/documents`);
}

export function getDocument(
  workspaceId: string,
  documentId: string,
): Promise<DocumentSummary> {
  return apiRequest<DocumentSummary>(
    `/workspaces/${workspaceId}/documents/${documentId}`,
  );
}

export function parseDocument(
  workspaceId: string,
  documentId: string,
): Promise<DocumentSummary> {
  return apiRequest<DocumentSummary>(
    `/workspaces/${workspaceId}/documents/${documentId}/parse`,
    { method: "POST" },
    120_000,
  );
}

export function deleteDocument(workspaceId: string, documentId: string): Promise<void> {
  return apiRequest<void>(`/workspaces/${workspaceId}/documents/${documentId}`, {
    method: "DELETE",
  });
}

export function getExtractedContent(
  workspaceId: string,
  documentId: string,
): Promise<ExtractedContent> {
  return apiRequest<ExtractedContent>(
    `/workspaces/${workspaceId}/documents/${documentId}/content`,
  );
}

export function getChunks(workspaceId: string, documentId: string): Promise<ChunkList> {
  return apiRequest<ChunkList>(
    `/workspaces/${workspaceId}/documents/${documentId}/chunks`,
  );
}

/**
 * Upload a document as multipart/form-data.
 *
 * `apiRequest` always sets a JSON content type, so this uses fetch directly.
 * The local token is still attached; the browser sets the multipart boundary.
 *
 * No `declared_media_type` is sent: the backend sniffs the real type from bytes,
 * so the browser's (often missing or aliased) `File.type` must not be trusted or
 * allowed to cause a spurious mismatch rejection.
 */
export async function uploadDocument(
  workspaceId: string,
  file: File,
  allowDuplicate = false,
): Promise<DocumentSummary> {
  const token = await getApiToken();
  const body = new FormData();
  body.append("file", file);
  body.append("allow_duplicate", String(allowDuplicate));

  const response = await fetch(`${API_BASE}/workspaces/${workspaceId}/documents`, {
    method: "POST",
    headers: { "X-AEGIS-Token": token },
    body,
  });

  if (!response.ok) {
    let code = "http_error";
    let message = `Upload failed with status ${response.status}`;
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

  return (await response.json()) as DocumentSummary;
}
