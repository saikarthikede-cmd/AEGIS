import { apiRequest } from "./api";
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
