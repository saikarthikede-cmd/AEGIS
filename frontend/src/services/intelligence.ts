import { apiRequest } from "./api";
import type {
  ContextResponse,
  IndexBuild,
  ModelStatus,
  SearchResponse,
} from "../types/api";

export function getModelStatus(workspaceId: string): Promise<ModelStatus> {
  return apiRequest<ModelStatus>(`/workspaces/${workspaceId}/intelligence/model`);
}

export function buildIndex(workspaceId: string): Promise<IndexBuild> {
  return apiRequest<IndexBuild>(
    `/workspaces/${workspaceId}/intelligence/index`,
    { method: "POST" },
    120_000,
  );
}

export function semanticSearch(
  workspaceId: string,
  query: string,
  limit = 10,
): Promise<SearchResponse> {
  return apiRequest<SearchResponse>(`/workspaces/${workspaceId}/intelligence/search`, {
    method: "POST",
    body: JSON.stringify({ query, limit }),
  });
}

export function assembleContext(
  workspaceId: string,
  query: string,
  maxTokens = 2048,
  limit = 10,
): Promise<ContextResponse> {
  return apiRequest<ContextResponse>(`/workspaces/${workspaceId}/intelligence/context`, {
    method: "POST",
    body: JSON.stringify({ query, limit, max_tokens: maxTokens }),
  });
}
