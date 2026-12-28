import { isTauri, invoke } from "@tauri-apps/api/core";
import { apiRequest } from "./api";

export interface ApprovalPreviewRequest {
  workspace_id: string;
  query: string;
  provider: string;
  agent: "architecture_analysis" | "security_analysis";
  task: string;
  limit: number;
  max_tokens: number;
  completion_tokens?: number;
  extra_masks?: string[];
  unmask?: string[];
}

export interface PreviewItem {
  id: string;
  category: string;
  label: string;
  action: "redacted" | "tokenized";
  count: number;
  can_unmask: boolean;
}

export interface PreviewReview {
  system_message: string;
  user_message: string;
  items: PreviewItem[];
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
  items: PreviewItem[];
  review: PreviewReview;
  unmatched_masks: string[];
}

export function revealToken(workspaceId: string, token: string): Promise<{ value: string }> {
  return apiRequest<{ value: string }>(`/workspaces/${workspaceId}/privacy/reveal`, {
    method: "POST",
    body: JSON.stringify({ token }),
  });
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
  return apiRequest<ApprovalPreview>(
    "/approvals/preview",
    {
      method: "POST",
      body: JSON.stringify(input),
    },
    120_000,
  );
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
  task_id: string | null;
  status: "suggested" | "unsupported" | "verified";
  leak_categories: string[];
  injection_signals: string[];
  notes: string[];
}

export async function executeApprovedPreview(preview: ApprovalPreview): Promise<ExecutionResult> {
  if (!preview.approval_id) throw new Error("No approval exists for this preview.");
  if (!preview.egress_enabled) throw new Error("External egress is disabled by configuration.");
  return apiRequest<ExecutionResult>(
    `/approvals/${preview.approval_id}/execute`,
    { method: "POST" },
    90_000,
  );
}

export async function rejectPreview(preview: ApprovalPreview): Promise<void> {
  if (!preview.approval_id) return;
  await apiRequest(`/approvals/${preview.approval_id}/reject`, { method: "POST" });
}
