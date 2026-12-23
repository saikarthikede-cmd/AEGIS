import { apiRequest } from "./api";
import type { WorkspaceList } from "../types/api";

export interface AgentSummary {
  name: string;
  title: string;
  description: string;
  execution_mode: string;
}

export interface AgentList {
  items: AgentSummary[];
  total: number;
}

export interface TaskRun {
  id: string;
  workspace_id: string;
  approval_id: string;
  agent: string;
  task: string;
  provider: string;
  model: string | null;
  status: string;
  payload_hash: string;
  result_id: string | null;
  result_status: string | null;
  error_code: string | null;
  started_at: string;
  finished_at: string | null;
}

export interface TaskRunList {
  items: TaskRun[];
  total: number;
  limit: number;
  offset: number;
}

export interface ResultSummary {
  result_id: string;
  task_run_id: string;
  task: string;
  agent: string;
  provider: string;
  model: string | null;
  status: string;
  payload_hash: string;
  received_at: string;
}

export interface ResultSummaryList {
  items: ResultSummary[];
  total: number;
  limit: number;
  offset: number;
}

export interface BrokeredResult {
  result_id: string;
  task: string;
  agent: string;
  provider: string;
  model: string;
  payload_hash: string;
  received_at: string;
  status: string;
  leak_categories: string[];
  injection_signals: string[];
  notes: string[];
  source_refs: Array<Record<string, string | number>>;
  text: string;
  payload_tokens: string[];
  restored_text?: string | null;
  restored_count?: number | null;
  unresolved_count?: number | null;
}

export function getAgents(): Promise<AgentList> {
  return apiRequest<AgentList>("/agents");
}

export function getTaskRuns(workspaceId: string, limit = 100): Promise<TaskRunList> {
  return apiRequest<TaskRunList>(
    `/workspaces/${workspaceId}/tasks?limit=${limit}&offset=0`,
  );
}

export function getResultSummaries(
  workspaceId: string,
  limit = 100,
): Promise<ResultSummaryList> {
  return apiRequest<ResultSummaryList>(
    `/workspaces/${workspaceId}/results?limit=${limit}&offset=0`,
  );
}

export function getBrokeredResult(
  workspaceId: string,
  resultId: string,
  restore = false,
): Promise<BrokeredResult> {
  const query = restore ? "?restore=true" : "";
  return apiRequest<BrokeredResult>(`/workspaces/${workspaceId}/results/${resultId}${query}`);
}

export function getWorkspaces(): Promise<WorkspaceList> {
  return apiRequest<WorkspaceList>("/workspaces");
}
