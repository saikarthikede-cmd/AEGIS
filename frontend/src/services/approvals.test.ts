import { afterEach, describe, expect, it, vi } from "vitest";

const apiRequest = vi.fn();
vi.mock("./api", () => ({ apiRequest: (...args: unknown[]) => apiRequest(...args) }));
vi.mock("@tauri-apps/api/core", () => ({ isTauri: () => true, invoke: vi.fn() }));

import { createApprovalPreview, executeApprovedPreview } from "./approvals";
import { EXECUTION_TIMEOUT_MESSAGE } from "../lib/approvalMessages";

afterEach(() => vi.clearAllMocks());

describe("long-running approval requests", () => {
  it("allows 120 seconds for preview model loading", async () => {
    apiRequest.mockResolvedValue({});
    await createApprovalPreview({
      workspace_id: "ws-1",
      query: "synthetic question",
      provider: "groq",
      agent: "architecture_analysis",
      task: "review",
      limit: 8,
      max_tokens: 2048,
    });
    expect(apiRequest.mock.calls[0][2]).toBe(120_000);
  });

  it("allows at least 90 seconds for execution", async () => {
    apiRequest.mockResolvedValue({});
    await executeApprovedPreview({
      approval_id: "approval-1",
      egress_enabled: true,
    } as never);
    expect(apiRequest.mock.calls[0][2]).toBeGreaterThanOrEqual(90_000);
  });

  it("explains that a timed-out send may have been sent and names the recovery pages", () => {
    expect(EXECUTION_TIMEOUT_MESSAGE).toMatch(/may have been sent/i);
    expect(EXECUTION_TIMEOUT_MESSAGE).toContain("Task Monitor");
    expect(EXECUTION_TIMEOUT_MESSAGE).toContain("Results");
  });
});
