import { apiRequest } from "./api";

export interface ProviderInfo {
  name: string;
  title: string;
  configured: boolean;
  egress_enabled: boolean;
  endpoint: string;
  model: string;
  key_prefixes: string[];
  data_warning: string;
}

export interface ProviderList {
  items: ProviderInfo[];
  total: number;
  egress_enabled: boolean;
}

export interface RecogniseKeyResult {
  provider: string | null;
  unsupported: string | null;
}

export function listProviders(): Promise<ProviderList> {
  return apiRequest<ProviderList>("/providers");
}

/** Suggest a provider for a pasted key, by prefix only (never by probing). */
export function recogniseKey(apiKey: string): Promise<RecogniseKeyResult> {
  return apiRequest<RecogniseKeyResult>("/providers/recognise", {
    method: "POST",
    body: JSON.stringify({ api_key: apiKey }),
  });
}

export function setProviderCredential(name: string, apiKey: string): Promise<void> {
  return apiRequest<void>(`/providers/${name}/credential`, {
    method: "PUT",
    body: JSON.stringify({ api_key: apiKey }),
  });
}

export function deleteProviderCredential(name: string): Promise<void> {
  return apiRequest<void>(`/providers/${name}/credential`, { method: "DELETE" });
}

export function setProviderModel(name: string, model: string): Promise<ProviderInfo> {
  return apiRequest<ProviderInfo>(`/providers/${name}/model`, {
    method: "PUT",
    body: JSON.stringify({ model }),
  });
}
