import { afterEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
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
const getEgressStatusMock = vi.fn();
const uploadDocumentMock = vi.fn();
const parseDocumentMock = vi.fn();
const listDocumentsMock = vi.fn();
const buildIndexMock = vi.fn();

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
}));
vi.mock("../services/egress", () => ({
  getEgressStatus: (...args: unknown[]) => getEgressStatusMock(...args),
}));
vi.mock("../services/documents", () => ({
  uploadDocument: (...args: unknown[]) => uploadDocumentMock(...args),
  parseDocument: (...args: unknown[]) => parseDocumentMock(...args),
  listDocuments: (...args: unknown[]) => listDocumentsMock(...args),
}));
vi.mock("../services/intelligence", () => ({
  buildIndex: (...args: unknown[]) => buildIndexMock(...args),
}));

import { AskPage } from "./AskPage";

function renderPage() {
  return render(
    <MemoryRouter>
      <AskPage />
    </MemoryRouter>,
  );
}

function setSelection(value: string) {
  Object.defineProperty(window, "getSelection", {
    configurable: true,
    value: () => ({ toString: () => value }),
  });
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

const workspace = {
  id: "ws-1",
  name: "Synthetic Workspace",
  description: null,
  mode: "strict_local",
  classification: "protected",
  created_at: "2026-12-07T12:00:00Z",
  updated_at: "2026-12-07T12:00:00Z",
};

function setupApi(egressEnabled: boolean) {
  apiRequest.mockImplementation((path: string) => {
    if (path === "/workspaces") return Promise.resolve({ items: [workspace], total: 1 });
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
  getEgressStatusMock.mockResolvedValue({ enabled: egressEnabled, user_controlled: true });
  listDocumentsMock.mockResolvedValue({ items: [], total: 0 });
  createApprovalPreview.mockResolvedValue(preview(egressEnabled));
}

afterEach(() => vi.clearAllMocks());

describe("AskPage", () => {
  it("shows the steps and the restrictive default destination", async () => {
    setupApi(false);
    renderPage();
    await screen.findByLabelText("Question");
    expect(screen.getByRole("heading", { name: "1. Add a document" })).toBeVisible();
    expect(screen.getByRole("heading", { name: "2. Ask" })).toBeVisible();
    expect(screen.getByRole("heading", { name: "3. Where may this go?" })).toBeVisible();
    expect(screen.getByRole("heading", { name: "4. Review before sending" })).toBeVisible();
    expect(screen.getByText("Stay on this computer")).toBeVisible();
    expect(screen.getByText("Sending is off — no network requests")).toBeVisible();
  });

  it("asks for confirmation before allowing AI review, then patches the workspace", async () => {
    setupApi(false);
    apiRequest.mockImplementation((path: string, init?: RequestInit) => {
      if (path === "/workspaces") return Promise.resolve({ items: [workspace], total: 1 });
      if (path === "/workspaces/ws-1" && init?.method === "PATCH") {
        return Promise.resolve({ ...workspace, mode: "controlled_external", classification: "internal" });
      }
      throw new Error(`unexpected API request: ${path}`);
    });
    renderPage();
    await screen.findByLabelText("Question");
    fireEvent.click(screen.getByRole("button", { name: /Allow AI review of this content/ }));

    const dialog = await screen.findByRole("dialog");
    expect(dialog).toHaveTextContent(/Controlled external/);
    fireEvent.click(within(dialog).getByRole("button", { name: "Allow AI review" }));
    await waitFor(() =>
      expect(apiRequest).toHaveBeenCalledWith(
        "/workspaces/ws-1",
        expect.objectContaining({ method: "PATCH" }),
      ),
    );
  });

  it("builds a preview, approves it, and blocks send while sending is off", async () => {
    setupApi(false);
    renderPage();
    await screen.findByLabelText("Question");
    fireEvent.change(screen.getByLabelText("Question"), { target: { value: "Review this" } });
    fireEvent.click(screen.getByRole("button", { name: "Build masked preview" }));
    await screen.findByText(/^SHA-256:/);
    const approve = screen.getByRole("button", { name: "Approve this exact payload" });
    fireEvent.click(approve);
    await waitFor(() => expect(approveExactPreview).toHaveBeenCalled());
    expect(screen.getByRole("button", { name: "Send approved request" })).toBeDisabled();
  });

  it("lets a reversible item be unmasked for one send by rebuilding the preview", async () => {
    setupApi(false);
    renderPage();
    await screen.findByLabelText("Question");
    fireEvent.change(screen.getByLabelText("Question"), { target: { value: "Review this" } });
    fireEvent.click(screen.getByRole("button", { name: "Build masked preview" }));
    await screen.findByText(/^SHA-256:/);
    fireEvent.click(screen.getByRole("checkbox", { name: "Show it for this send" }));
    await waitFor(() => expect(createApprovalPreview).toHaveBeenCalledTimes(2));
    expect(createApprovalPreview.mock.calls.at(-1)?.[0].unmask).toContain(
      "[[AEGIS:TOKEN:" + "a".repeat(32) + "]]",
    );
  });

  it("hides two items and keeps both hidden (A1)", async () => {
    setupApi(false);
    renderPage();
    await screen.findByLabelText("Question");
    fireEvent.change(screen.getByLabelText("Question"), { target: { value: "Review this" } });
    fireEvent.click(screen.getByRole("button", { name: "Build masked preview" }));
    await screen.findByText(/^SHA-256:/);

    const userMessage = screen.getByText(/Contact/).closest("pre");
    setSelection("first phrase");
    fireEvent.mouseUp(userMessage!);
    fireEvent.click(screen.getByRole("button", { name: "Also hide this" }));
    await waitFor(() => expect(createApprovalPreview).toHaveBeenCalledTimes(2));

    setSelection("second phrase");
    fireEvent.mouseUp(userMessage!);
    fireEvent.click(screen.getByRole("button", { name: "Also hide this" }));
    await waitFor(() => expect(createApprovalPreview).toHaveBeenCalledTimes(3));
    expect(createApprovalPreview.mock.calls.at(-1)?.[0].extra_masks).toEqual([
      "first phrase",
      "second phrase",
    ]);
  });

  it("keeps hidden items hidden when an email is unmasked, and rebuilds (A1)", async () => {
    setupApi(false);
    renderPage();
    await screen.findByLabelText("Question");
    fireEvent.change(screen.getByLabelText("Question"), { target: { value: "Review this" } });
    fireEvent.click(screen.getByRole("button", { name: "Build masked preview" }));
    await screen.findByText(/^SHA-256:/);

    const userMessage = screen.getByText(/Contact/).closest("pre");
    setSelection("hidden phrase");
    fireEvent.mouseUp(userMessage!);
    fireEvent.click(screen.getByRole("button", { name: "Also hide this" }));
    await waitFor(() => expect(createApprovalPreview).toHaveBeenCalledTimes(2));

    fireEvent.click(screen.getByRole("checkbox", { name: "Show it for this send" }));
    await waitFor(() => expect(createApprovalPreview).toHaveBeenCalledTimes(3));
    expect(createApprovalPreview.mock.calls.at(-1)?.[0].extra_masks).toEqual(["hidden phrase"]);

    fireEvent.click(screen.getByRole("button", { name: "Rebuild masked preview" }));
    await waitFor(() => expect(createApprovalPreview).toHaveBeenCalledTimes(4));
    expect(createApprovalPreview.mock.calls.at(-1)?.[0].extra_masks).toEqual(["hidden phrase"]);
  });

  it("does not carry an unmask choice into a changed question", async () => {
    setupApi(false);
    renderPage();
    await screen.findByLabelText("Question");
    fireEvent.change(screen.getByLabelText("Question"), { target: { value: "Review this" } });
    fireEvent.click(screen.getByRole("button", { name: "Build masked preview" }));
    await screen.findByText(/^SHA-256:/);
    fireEvent.click(screen.getByRole("checkbox", { name: "Show it for this send" }));
    await waitFor(() => expect(createApprovalPreview).toHaveBeenCalledTimes(2));

    fireEvent.change(screen.getByLabelText("Question"), { target: { value: "A different question" } });
    fireEvent.click(screen.getByRole("button", { name: "Build masked preview" }));
    await waitFor(() => expect(createApprovalPreview).toHaveBeenCalledTimes(3));
    expect(createApprovalPreview.mock.calls.at(-1)?.[0].unmask).toEqual([]);
  });

  it("offers always-hide on the Ask page too (A3)", async () => {
    setupApi(false);
    renderPage();
    await screen.findByLabelText("Question");
    fireEvent.change(screen.getByLabelText("Question"), { target: { value: "Review this" } });
    fireEvent.click(screen.getByRole("button", { name: "Build masked preview" }));
    await screen.findByText(/^SHA-256:/);

    const userMessage = screen.getByText(/Contact/).closest("pre");
    setSelection("a phrase");
    fireEvent.mouseUp(userMessage!);
    expect(screen.getByLabelText("Always hide this (add to Company words)")).toBeVisible();
    // The Ask page shares the same review panel, so it also has the secret
    // guard and the unmask control.
    expect(screen.getByText("Secrets can never be shown")).toBeVisible();
    expect(screen.getByRole("checkbox", { name: "Show it for this send" })).toBeVisible();
  });

  it("uploads a dropped file, parses it and builds the index automatically", async () => {
    setupApi(false);
    uploadDocumentMock.mockResolvedValue({ id: "doc-1", original_filename: "notes.txt", status: "uploaded" });
    parseDocumentMock.mockResolvedValue({ id: "doc-1", original_filename: "notes.txt", status: "parsed" });
    buildIndexMock.mockResolvedValue({ chunk_count: 3, generation: "gen-1" });
    renderPage();
    await screen.findByLabelText("Question");

    const input = document.querySelector("#ask-document-upload") as HTMLInputElement;
    const file = new File(["hello"], "notes.txt", { type: "text/plain" });
    fireEvent.change(input, { target: { files: [file] } });

    await waitFor(() => expect(uploadDocumentMock).toHaveBeenCalledWith("ws-1", file));
    expect(parseDocumentMock).toHaveBeenCalledWith("ws-1", "doc-1");
    expect(buildIndexMock).toHaveBeenCalledWith("ws-1");
    expect(await screen.findByText(/parsed and indexed/)).toBeVisible();
  });
});
