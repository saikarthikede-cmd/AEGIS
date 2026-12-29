import { afterEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";

const apiRequest = vi.fn();
const registerTauriApprovalKey = vi.fn().mockResolvedValue(undefined);
const createApprovalPreview = vi.fn();
const approveExactPreview = vi.fn().mockResolvedValue(undefined);
const executeApprovedPreview = vi.fn();
const rejectPreview = vi.fn().mockResolvedValue(undefined);
const revealToken = vi.fn();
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
  revealToken: (...args: unknown[]) => revealToken(...args),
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
    items: [
      { id: "[[AEGIS:TOKEN:" + "a".repeat(32) + "]]", category: "email", label: "Email 1", action: "tokenized", count: 1, can_unmask: true },
      { id: "[[AEGIS:TOKEN:" + "b".repeat(32) + "]]", category: "person", label: "Person 1", action: "tokenized", count: 1, can_unmask: true },
      { id: "secret:api_key:1:2", category: "api_key", label: "Api Key 1", action: "redacted", count: 1, can_unmask: false },
    ],
    review: {
      system_message: "Review only the user message.",
      user_message: "Contact [[AEGIS:TOKEN:" + "a".repeat(32) + "]] about the account.",
      items: [],
    },
    unmatched_masks: [],
  };
}

function setupApi(egressEnabled: boolean) {
  apiRequest.mockImplementation((path: string) => {
    if (path === "/company-terms") {
      return Promise.resolve({ terms: [], total: 0, limit: 5000 });
    }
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

  it("shows readable messages, collapsed bytes, and item actions by category", async () => {
    setupApi(false);
    revealToken.mockResolvedValue({ value: "alice@example.com" });
    renderPage();
    fireEvent.change(await screen.findByLabelText("Question"), { target: { value: "Review this" } });
    fireEvent.click(screen.getByRole("button", { name: "Build sanitized preview" }));

    await screen.findByText("System message");
    expect(screen.getByText("User message (masked)")).toBeVisible();
    const exact = screen.getByText("Exact bytes (source of SHA-256)").closest("details");
    expect(exact).not.toHaveAttribute("open");
    expect(screen.getByText(/Email 1 · email · tokenized/)).toBeVisible();
    expect(screen.getByText(/Person 1 · person · tokenized/)).toBeVisible();
    expect(screen.getByText(/Secrets can never be shown/)).toBeVisible();
    expect(screen.getAllByRole("checkbox", { name: "Show it for this send" })).toHaveLength(2);
    expect(screen.getAllByRole("button", { name: "Check what this was" })).toHaveLength(2);
    fireEvent.click(screen.getAllByRole("button", { name: "Check what this was" })[0]);
    await screen.findByText("alice@example.com");
    expect(revealToken).toHaveBeenCalledWith("ws-1", expect.stringContaining("AEGIS:TOKEN"));
  });

  it("hides two items and keeps both hidden (A1)", async () => {
    setupApi(false);
    renderPage();
    fireEvent.change(await screen.findByLabelText("Question"), { target: { value: "Review this" } });
    fireEvent.click(screen.getByRole("button", { name: "Build sanitized preview" }));
    await screen.findByText("User message (masked)");

    const userMessage = screen.getByText(/Contact/).closest("pre");
    // Hide A.
    Object.defineProperty(window, "getSelection", { configurable: true, value: () => ({ toString: () => "first phrase" }) });
    fireEvent.mouseUp(userMessage!);
    fireEvent.click(screen.getByRole("button", { name: "Also hide this" }));
    await waitFor(() => expect(createApprovalPreview).toHaveBeenCalledTimes(2));
    expect(createApprovalPreview.mock.calls.at(-1)?.[0].extra_masks).toEqual(["first phrase"]);

    // Hide B: the full list is still sent, so A stays hidden.
    Object.defineProperty(window, "getSelection", { configurable: true, value: () => ({ toString: () => "second phrase" }) });
    fireEvent.mouseUp(userMessage!);
    fireEvent.click(screen.getByRole("button", { name: "Also hide this" }));
    await waitFor(() => expect(createApprovalPreview).toHaveBeenCalledTimes(3));
    expect(createApprovalPreview.mock.calls.at(-1)?.[0].extra_masks).toEqual([
      "first phrase",
      "second phrase",
    ]);
  });

  it("keeps hidden items hidden when an email is unmasked (A1)", async () => {
    setupApi(false);
    renderPage();
    fireEvent.change(await screen.findByLabelText("Question"), { target: { value: "Review this" } });
    fireEvent.click(screen.getByRole("button", { name: "Build sanitized preview" }));
    await screen.findByText("User message (masked)");

    const userMessage = screen.getByText(/Contact/).closest("pre");
    Object.defineProperty(window, "getSelection", { configurable: true, value: () => ({ toString: () => "hidden phrase" }) });
    fireEvent.mouseUp(userMessage!);
    fireEvent.click(screen.getByRole("button", { name: "Also hide this" }));
    await waitFor(() => expect(createApprovalPreview).toHaveBeenCalledTimes(2));

    fireEvent.click(screen.getAllByRole("checkbox", { name: "Show it for this send" })[0]);
    await waitFor(() => expect(createApprovalPreview).toHaveBeenCalledTimes(3));
    const last = createApprovalPreview.mock.calls.at(-1)?.[0];
    expect(last.extra_masks).toEqual(["hidden phrase"]);
    expect(last.unmask).toContain("[[AEGIS:TOKEN:" + "a".repeat(32) + "]]");
  });

  it("keeps hidden items hidden when the preview is rebuilt (A1)", async () => {
    setupApi(false);
    renderPage();
    fireEvent.change(await screen.findByLabelText("Question"), { target: { value: "Review this" } });
    fireEvent.click(screen.getByRole("button", { name: "Build sanitized preview" }));
    await screen.findByText("User message (masked)");

    const userMessage = screen.getByText(/Contact/).closest("pre");
    Object.defineProperty(window, "getSelection", { configurable: true, value: () => ({ toString: () => "hidden phrase" }) });
    fireEvent.mouseUp(userMessage!);
    fireEvent.click(screen.getByRole("button", { name: "Also hide this" }));
    await waitFor(() => expect(createApprovalPreview).toHaveBeenCalledTimes(2));

    fireEvent.click(screen.getByRole("button", { name: "Rebuild sanitized preview" }));
    await waitFor(() => expect(createApprovalPreview).toHaveBeenCalledTimes(3));
    expect(createApprovalPreview.mock.calls.at(-1)?.[0].extra_masks).toEqual(["hidden phrase"]);
  });

  it("clears hidden items and says so when the question changes (A1)", async () => {
    setupApi(false);
    renderPage();
    fireEvent.change(await screen.findByLabelText("Question"), { target: { value: "Review this" } });
    fireEvent.click(screen.getByRole("button", { name: "Build sanitized preview" }));
    await screen.findByText("User message (masked)");
    const userMessage = screen.getByText(/Contact/).closest("pre");
    Object.defineProperty(window, "getSelection", { configurable: true, value: () => ({ toString: () => "hidden phrase" }) });
    fireEvent.mouseUp(userMessage!);
    fireEvent.click(screen.getByRole("button", { name: "Also hide this" }));
    await waitFor(() => expect(createApprovalPreview).toHaveBeenCalledTimes(2));

    fireEvent.change(screen.getByLabelText("Question"), { target: { value: "A new question" } });
    expect(await screen.findByText(/Hidden items were cleared because/)).toBeVisible();
  });

  it("refuses the 51st hidden item instead of dropping it silently (A1)", async () => {
    setupApi(false);
    renderPage();
    fireEvent.change(await screen.findByLabelText("Question"), { target: { value: "Review this" } });
    fireEvent.click(screen.getByRole("button", { name: "Build sanitized preview" }));
    await screen.findByText("User message (masked)");

    const userMessage = screen.getByText(/Contact/).closest("pre");
    for (let i = 0; i < 50; i += 1) {
      Object.defineProperty(window, "getSelection", { configurable: true, value: () => ({ toString: () => `phrase-${i}` }) });
      fireEvent.mouseUp(userMessage!);
      fireEvent.click(screen.getByRole("button", { name: "Also hide this" }));
      await waitFor(() => expect(createApprovalPreview).toHaveBeenCalledTimes(i + 2));
    }
    Object.defineProperty(window, "getSelection", { configurable: true, value: () => ({ toString: () => "phrase-51" }) });
    fireEvent.mouseUp(userMessage!);
    fireEvent.click(screen.getByRole("button", { name: "Also hide this" }));
    expect(await screen.findByText(/at most 50 items/i)).toBeVisible();
    expect(createApprovalPreview).toHaveBeenCalledTimes(51);
  });

  it("always-hide adds the company word first, then builds a valid preview (A2)", async () => {
    setupApi(false);
    renderPage();
    fireEvent.change(await screen.findByLabelText("Question"), { target: { value: "Review this" } });
    fireEvent.click(screen.getByRole("button", { name: "Build sanitized preview" }));
    await screen.findByText("User message (masked)");

    const userMessage = screen.getByText(/Contact/).closest("pre");
    Object.defineProperty(window, "getSelection", { configurable: true, value: () => ({ toString: () => "confidential phrase" }) });
    fireEvent.mouseUp(userMessage!);
    fireEvent.click(screen.getByLabelText("Always hide this (add to Company words)"));
    fireEvent.click(screen.getByRole("button", { name: "Also hide this" }));
    await waitFor(() =>
      expect(apiRequest).toHaveBeenCalledWith("/company-terms", expect.objectContaining({ method: "POST" })),
    );
    // The company word is added before the rebuild, and the phrase is not left as
    // a per-send extra mask.
    const last = createApprovalPreview.mock.calls.at(-1)?.[0];
    expect(last.extra_masks).not.toContain("confidential phrase");
  });

  it("shows the newest preview when a hide finds nothing (A2)", async () => {
    setupApi(false);
    renderPage();
    fireEvent.change(await screen.findByLabelText("Question"), { target: { value: "Review this" } });
    fireEvent.click(screen.getByRole("button", { name: "Build sanitized preview" }));
    await screen.findByText("User message (masked)");

    createApprovalPreview.mockResolvedValueOnce({
      ...preview(false),
      payload_hash: "b".repeat(64),
      unmatched_masks: ["nowhere text"],
    });
    const userMessage = screen.getByText(/Contact/).closest("pre");
    Object.defineProperty(window, "getSelection", { configurable: true, value: () => ({ toString: () => "nowhere text" }) });
    fireEvent.mouseUp(userMessage!);
    fireEvent.click(screen.getByRole("button", { name: "Also hide this" }));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(/was not found in the question or the sources/i);
    // The newest preview is shown beside the message.
    expect(screen.getByText(/SHA-256: b{64}/)).toBeVisible();
  });

  it("returns the stage to not-approved after a review change (A2)", async () => {
    setupApi(true);
    renderPage();
    fireEvent.change(await screen.findByLabelText("Question"), { target: { value: "Review this" } });
    fireEvent.click(screen.getByRole("button", { name: "Build sanitized preview" }));
    const approve = await screen.findByRole("button", { name: "Approve this exact payload" });
    fireEvent.click(approve);
    await waitFor(() => expect(approveExactPreview).toHaveBeenCalled());
    expect(screen.getByRole("button", { name: "Send approved request" })).toBeEnabled();

    // Any review change returns the stage to not-approved.
    fireEvent.click(screen.getAllByRole("checkbox", { name: "Show it for this send" })[0]);
    await waitFor(() => expect(createApprovalPreview).toHaveBeenCalledTimes(2));
    expect(screen.getByRole("button", { name: "Send approved request" })).toBeDisabled();
  });

  it("allows showing a reversible item only by rebuilding the preview", async () => {
    setupApi(false);
    renderPage();
    fireEvent.change(await screen.findByLabelText("Question"), { target: { value: "Review this" } });
    fireEvent.click(screen.getByRole("button", { name: "Build sanitized preview" }));
    await screen.findByText("User message (masked)");
    fireEvent.click(screen.getAllByRole("checkbox", { name: "Show it for this send" })[0]);
    await waitFor(() => expect(createApprovalPreview).toHaveBeenCalledTimes(2));
    expect(createApprovalPreview.mock.calls.at(-1)?.[0].unmask).toContain("[[AEGIS:TOKEN:" + "a".repeat(32) + "]]");
    expect(screen.queryByText(/Approval recorded/)).not.toBeInTheDocument();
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


