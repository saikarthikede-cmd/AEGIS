import { apiRequest } from "./api";

export interface AuditEvent {
  seq: number;
  id: string;
  occurred_at: string;
  event_type: string;
  actor: string;
  workspace_id: string | null;
  payload: Record<string, unknown>;
  prev_hash: string;
  entry_hash: string;
}

export interface AuditEventList {
  items: AuditEvent[];
  total: number;
  limit: number;
  offset: number;
}

export interface AuditChainStatus {
  ok: boolean;
  first_bad_seq: number | null;
  event_count: number;
}

export interface AuditQuery {
  workspaceId?: string;
  eventType?: string;
  limit?: number;
  offset?: number;
}

export function listAuditEvents(query: AuditQuery = {}): Promise<AuditEventList> {
  const params = new URLSearchParams();
  if (query.workspaceId) params.set("workspace_id", query.workspaceId);
  if (query.eventType) params.set("event_type", query.eventType);
  params.set("limit", String(query.limit ?? 100));
  params.set("offset", String(query.offset ?? 0));
  return apiRequest<AuditEventList>(`/audit/events?${params.toString()}`);
}

export function verifyAuditChain(): Promise<AuditChainStatus> {
  return apiRequest<AuditChainStatus>("/audit/verify");
}
