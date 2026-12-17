// Plain-language explanations for policy denials and preview errors, so the
// Approval screen tells the user *why* a payload cannot be sent and *what to do
// next*, with a link to the page that fixes it.

export interface DenialGuidance {
  sentence: string;
  nextStep: string;
  linkPath?: string;
  linkLabel?: string;
}

const GUIDANCE: Record<string, DenialGuidance> = {
  // Policy denial reasons (policy_engine/engine.py).
  strict_local_mode_blocks_disclosure: {
    sentence:
      "This workspace is Local only, so nothing is ever sent from it.",
    nextStep:
      "If this review needs the provider, change the workspace to Controlled external in Workspaces and approve the new preview.",
    linkPath: "/workspaces",
    linkLabel: "Open Workspaces",
  },
  mode_not_permitted: {
    sentence: "This workspace is not in a mode that permits sending.",
    nextStep: "Set the workspace to Controlled external in Workspaces, then rebuild the preview.",
    linkPath: "/workspaces",
    linkLabel: "Open Workspaces",
  },
  protected_content_not_disclosable: {
    sentence:
      "Protected content is never sent, whatever the mode.",
    nextStep:
      "Lower the workspace classification only if that is correct for this data, or keep the review local.",
    linkPath: "/workspaces",
    linkLabel: "Open Workspaces",
  },
  residual_secrets_present: {
    sentence:
      "A secret-like value remained after masking, so sending is refused.",
    nextStep:
      "Re-scan and sanitize the source documents in the Privacy Center, then build a new preview.",
    linkPath: "/privacy",
    linkLabel: "Open Privacy Center",
  },
  payload_not_sanitized: {
    sentence: "This payload has not been sanitized.",
    nextStep: "Run sanitization for the workspace documents, then build a new preview.",
    linkPath: "/privacy",
    linkLabel: "Open Privacy Center",
  },
  provider_not_allowlisted: {
    sentence: "This provider is not allowlisted.",
    nextStep: "Only Groq is permitted in this build. Rebuild the preview with provider Groq.",
  },
  provider_required: {
    sentence: "No provider was selected.",
    nextStep: "Rebuild the preview with provider Groq.",
  },
  agent_not_allowlisted: {
    sentence: "This agent is not allowlisted.",
    nextStep: "Choose Architecture or Security analysis and rebuild the preview.",
  },
  agent_required: {
    sentence: "No agent was selected.",
    nextStep: "Choose an agent and rebuild the preview.",
  },
  task_required: {
    sentence: "A task purpose is required.",
    nextStep: "Enter a task purpose and rebuild the preview.",
  },
  approval_required: {
    sentence: "This payload is not bound to an approval.",
    nextStep: "Build a fresh preview and approve it.",
  },
  approval_payload_mismatch: {
    sentence: "The approval does not match these exact bytes.",
    nextStep: "Build a fresh preview and approve the current bytes.",
  },
  cumulative_disclosure_limit_exceeded: {
    sentence:
      "Sending this would exceed the workspace's cumulative disclosure limit (anti-mosaic).",
    nextStep:
      "Review the disclosure ledger in the Audit Center, or start a new workspace for this review.",
    linkPath: "/audit",
    linkLabel: "Open Audit Center",
  },
  policy_version_mismatch: {
    sentence: "The policy version changed since this preview was built.",
    nextStep: "Rebuild the preview so it uses the current policy version.",
  },
  // Preview error codes raised by the API.
  no_matching_content: {
    sentence: "No matching content was found in this workspace.",
    nextStep:
      "Add or parse the relevant documents, rebuild the index in Intelligence, then try again.",
    linkPath: "/intelligence",
    linkLabel: "Open Intelligence",
  },
  workspace_index_unavailable: {
    sentence: "This workspace has no usable search index.",
    nextStep: "Build the workspace index in Intelligence, then build the preview again.",
    linkPath: "/intelligence",
    linkLabel: "Open Intelligence",
  },
  embedding_model_unavailable: {
    sentence: "The local search model is unavailable.",
    nextStep:
      "Provision the local embedding model, then rebuild the index in Intelligence.",
    linkPath: "/intelligence",
    linkLabel: "Open Intelligence",
  },
};

export const EXECUTION_TIMEOUT_MESSAGE =
  "The request may have been sent, but the response did not arrive before the UI timed out. Check Task Monitor and Results before trying again; this approval is single-use.";

export function sendingStatus(enabled: boolean | null | undefined): {
  label: string;
  description: string;
} {
  if (enabled === true) {
    return {
      label: "Enabled",
      description:
        "An administrator has enabled sending; each request still needs your signed approval.",
    };
  }
  if (enabled === false) {
    return {
      label: "Disabled",
      description:
        "Disabled by default. Ask an administrator to enable the machine policy switch if sending is required.",
    };
  }
  return {
    label: "Unknown",
    description: "Could not read the current provider setting.",
  };
}

export function denialGuidance(reason: string | undefined): DenialGuidance | null {
  if (!reason) return null;
  return GUIDANCE[reason] ?? null;
}
