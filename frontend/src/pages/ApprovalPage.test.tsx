import { afterEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";

const apiRequest = vi.fn();
const registerTauriApprovalKey = vi.fn().mockResolvedValue(undefined);
const createApprovalPreview = vi.fn();
const approveExactPreview = vi.fn().mockResolvedValue(undefined);
const executeApprovedPreview = vi.fn();
const rejectPreview = vi.fn().mockResolvedValue(undefined);
const getBrokeredResult = vi.fn();
const listProvidersMock = vi.fn();

vi.mock("../services/api", () => ({
  ApiError: class ApiError extends Error {
    code: string;
    constructor(_status: number, code: string, message: string) {
      super(message);
      this.code = code;
      this.name = "ApiError";
    }
  },
  apiRequest: (...args: unknown[]) => apiRequest(...args),
}));
vi.mock("../services/approvals", () => ({
  registerTauriApprovalKey: (...args: unknown[]) => registerTauriApprovalKey(...args),
  createApprovalPreview: (...args: unknown[]) => createApprovalPreview(...args),
  approveExactPreview: (...args: unknown[]) => approveExactPreview(...args),
  executeApprovedPreview: (...args: unknown[]) => executeApprovedPreview(...args),
  rejectPreview: (...args: unknown[]) => rejectPreview(...args),
}));
vi.mock("../services/history", () => ({
  getBrokeredResult: (...args: unknown[]) => getBrokeredResult(...args),
}));
vi.mock("../services/providers", () => ({
  listProviders: (...args: unknown[]) => listProvidersMock(...args),
  setProviderCredential: vi.fn().mockResolvedValue(undefined),
  deleteProviderCredential: vi.fn().mockResolvedValue(undefined),
  setProviderModel: vi.fn().mockResolvedValue(undefined),
  recogniseKey: vi.fn().mockResolvedValue({ provider: "groq", unsupported: null }),
}));

import { ApiError } from "../services/api";
import { ApprovalPage } from "./ApprovalPage";

function renderPage() {
  return render(
    <MemoryRouter>
      <ApprovalPage />
    </MemoryRouter>,
  );
}

function preview(egressEnabled: boolean) {
  return {
    approval_id: "approval-1",
    approval_required: true,
    expires_at: "2026-12-17T12:00:00Z",
    provider: "groq",
    model: "test-model",
    agent: "architecture_analysis",
    task: "synthetic review",
    payload_hash: "a".repeat(64),
    payload: '{"messages":[]}',
    source_refs: [],
    policy: {
      decision: "allow",
      allowed: true,
      reason: "all_checks_passed",
      matched_rules: [],
      policy_version: "1",
    },
    egress_enabled: egressEnabled,
    challenge_b64: "challenge",
  };
}

function setupApi(egressEnabled: boolean) {
  apiRequest.mockImplementation((path: string) => {
    if (path === "/workspaces") {
      return Promise.resolve({
        items: [
          {
            id: "ws-1",
            name: "Synthetic Workspace",
            mode: "controlled_external",
            classification: "internal",
          },
        ],
        total: 1,
      });
    }
    throw new Error(`unexpected API request: ${path}`);
  });
  listProvidersMock.mockResolvedValue({
    items: [
      {
        name: "groq",
        title: "Groq",
        configured: true,
        egress_enabled: egressEnabled,
        endpoint: "https://api.groq.com/openai/v1",
        model: "test-model",
        key_prefixes: ["gsk_"],
        data_warning: "Groq: check the current terms.",
      },
    ],
    total: 1,
    egress_enabled: egressEnabled,
  });
  createApprovalPreview.mockResolvedValue(preview(egressEnabled));
}

afterEach(() => vi.clearAllMocks());

describe("ApprovalPage sending status", () => {
  it("keeps Send disabled when egress is off, even after approval", async () => {
    setupApi(false);
    renderPage();
    await screen.findByText("Sending is off — no network requests");

    fireEvent.change(screen.getByPlaceholderText("What should the selected agent analyze?"), {
      target: { value: "What does the synthetic document say?" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Build sanitized preview" }));
    const approveButton = await screen.findByRole("button", { name: "Approve this exact payload" });
    fireEvent.click(approveButton);
    await waitFor(() => expect(approveExactPreview).toHaveBeenCalled());

    expect(screen.getByRole("button", { name: "Send approved request" })).toBeDisabled();
    expect(screen.getAllByText(/Sending is off/).length).toBeGreaterThan(0);
  });

  it("enables Send after approval when egress is on", async () => {
    setupApi(true);
    renderPage();
    await screen.findByText("Sending is on");

    fireEvent.change(screen.getByPlaceholderText("What should the selected agent analyze?"), {
      target: { value: "What does the synthetic document say?" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Build sanitized preview" }));
    const approveButton = await screen.findByRole("button", { name: "Approve this exact payload" });
    fireEvent.click(approveButton);
    await waitFor(() => expect(approveExactPreview).toHaveBeenCalled());

    expect(screen.getByRole("button", { name: "Send approved request" })).toBeEnabled();
    expect(screen.getAllByText(/Sending is on/).length).toBeGreaterThan(0);
  });

  it("reports that a timed-out request may have been sent and where to check", async () => {
    setupApi(true);
    executeApprovedPreview.mockRejectedValue(new ApiError(0, "timeout", "timed out"));
    renderPage();
    await screen.findByText("Sending is on");

    fireEvent.change(screen.getByPlaceholderText("What should the selected agent analyze?"), {
      target: { value: "What does the synthetic document say?" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Build sanitized preview" }));
    const approveButton = await screen.findByRole("button", { name: "Approve this exact payload" });
    fireEvent.click(approveButton);
    await waitFor(() => expect(approveExactPreview).toHaveBeenCalled());
    fireEvent.click(screen.getByRole("button", { name: "Send approved request" }));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(/request may have been sent/i);
    expect(alert).toHaveTextContent("Task Monitor");
    expect(alert).toHaveTextContent("Results");
    expect(screen.getByRole("button", { name: "Send approved request" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Reject" })).toBeDisabled();
  });

  it.each([
    ["Question", "A different question"],
    ["Task purpose", "Another task"],
    ["Agent", "security_analysis"],
  ])("discards the approval when %s changes", async (label, value) => {
    setupApi(true);
    renderPage();
    fireEvent.change(await screen.findByLabelText("Question"), { target: { value: "Review this" } });
    fireEvent.click(screen.getByRole("button", { name: "Build sanitized preview" }));
    const approve = await screen.findByRole("button", { name: "Approve this exact payload" });
    fireEvent.click(approve);
    const send = screen.getByRole("button", { name: "Send approved request" });
    await waitFor(() => expect(send).toBeEnabled());
    expect(approve).toBeDisabled();
    expect(screen.getByRole("button", { name: "Reject" })).toBeDisabled();
    fireEvent.change(screen.getByLabelText(label), { target: { value } });
    expect(send).not.toBeInTheDocument();
    expect(screen.queryByText(/Approval recorded/)).not.toBeInTheDocument();
    expect(executeApprovedPreview).not.toHaveBeenCalled();
  });
});
