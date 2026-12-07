import { isTauri, invoke } from "@tauri-apps/api/core";
import { apiRequest } from "./api";

export interface ApprovalPreviewRequest {
  workspace_id: string;
  query: string;
  provider: "groq";
  agent: "architecture_analysis" | "security_analysis";
  task: string;
  limit: number;
  max_tokens: number;
  completion_tokens?: number;
}

export interface ApprovalPreview {
  approval_id: string | null;
  approval_required: boolean;
  expires_at: string | null;
  provider: string;
  model: string;
  agent: string;
  task: string;
  payload_hash: string;
  payload: string;
  source_refs: Array<Record<string, string | number>>;
  policy: {
    decision: "allow" | "deny";
    allowed: boolean;
    reason: string;
    matched_rules: string[];
    policy_version: string;
  };
  egress_enabled: boolean;
  challenge_b64: string | null;
}

export async function registerTauriApprovalKey(): Promise<void> {
  if (!isTauri()) throw new Error("Approval requires the AEGIS desktop application.");
  const publicKey = await invoke<string>("get_approval_public_key");
  await apiRequest<void>("/approvals/desktop-key", {
    method: "POST",
    body: JSON.stringify({ public_key: publicKey }),
  });
}

export function createApprovalPreview(
  input: ApprovalPreviewRequest,
): Promise<ApprovalPreview> {
  return apiRequest<ApprovalPreview>("/approvals/preview", {
    method: "POST",
    body: JSON.stringify(input),
  });
}

export async function approveExactPreview(preview: ApprovalPreview): Promise<void> {
  if (!isTauri()) throw new Error("Approval requires the AEGIS desktop application.");
  if (!preview.approval_id || !preview.challenge_b64) {
    throw new Error("This preview is not eligible for approval.");
  }
  const signature = await invoke<string>("sign_disclosure_approval", {
    challengeB64: preview.challenge_b64,
  });
  await apiRequest(`/approvals/${preview.approval_id}/approve`, {
    method: "POST",
    body: JSON.stringify({ signature_b64: signature }),
  });
}

export interface ExecutionResult {
  result_id: string;
  status: "suggested" | "unsupported" | "verified";
  leak_categories: string[];
  injection_signals: string[];
  notes: string[];
}

export interface BrokeredResult extends ExecutionResult {
  task: string;
  agent: string;
  provider: string;
  model: string;
  payload_hash: string;
  received_at: string;
  source_refs: Array<Record<string, string | number>>;
  text: string;
}

export async function executeApprovedPreview(preview: ApprovalPreview): Promise<ExecutionResult> {
  if (!preview.approval_id) throw new Error("No approval exists for this preview.");
  if (!preview.egress_enabled) throw new Error("External egress is disabled by configuration.");
  return apiRequest<ExecutionResult>(`/approvals/${preview.approval_id}/execute`, {
    method: "POST",
  });
}

export async function getBrokeredResult(workspaceId: string, resultId: string): Promise<BrokeredResult> {
  return apiRequest<BrokeredResult>(`/workspaces/${workspaceId}/results/${resultId}`);
}

export async function rejectPreview(preview: ApprovalPreview): Promise<void> {
  if (!preview.approval_id) return;
  await apiRequest(`/approvals/${preview.approval_id}/reject`, { method: "POST" });
}
