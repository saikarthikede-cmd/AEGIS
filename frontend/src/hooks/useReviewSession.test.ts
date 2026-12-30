import { afterEach, describe, expect, it, vi } from "vitest";
import { act, renderHook } from "@testing-library/react";

const createApprovalPreview = vi.fn();

vi.mock("../services/api", () => ({
  ApiError: class ApiError extends Error {
    code: string;
    constructor(_status: number, code: string, message: string) {
      super(message);
      this.code = code;
      this.name = "ApiError";
    }
  },
  apiRequest: vi.fn().mockResolvedValue(undefined),
}));
vi.mock("../services/approvals", () => ({
  createApprovalPreview: (...args: unknown[]) => createApprovalPreview(...args),
  approveExactPreview: vi.fn(),
  executeApprovedPreview: vi.fn().mockResolvedValue({ result_id: "result-1" }),
  rejectPreview: vi.fn(),
  revealToken: vi.fn(),
}));
vi.mock("../services/history", () => ({ getBrokeredResult: vi.fn() }));

import { useReviewSession } from "./useReviewSession";

function previewWith(hash: string) {
  return {
    approval_id: "approval-1",
    approval_required: true,
    expires_at: null,
    provider: "groq",
    model: "m",
    agent: "architecture_analysis",
    task: "t",
    payload_hash: hash,
    payload: "{}",
    source_refs: [],
    policy: { decision: "allow", allowed: true, reason: "ok", matched_rules: [], policy_version: "1" },
    egress_enabled: false,
    challenge_b64: "c",
    items: [],
    review: { system_message: "", user_message: "", items: [] },
    unmatched_masks: [],
  };
}

const context = {
  workspaceId: "ws-1",
  query: "q",
  task: "t",
  agent: "architecture_analysis" as const,
  provider: "groq",
};

afterEach(() => vi.clearAllMocks());

describe("useReviewSession", () => {
  it("does not let an older response replace a newer one (A2)", async () => {
    let resolveFirst: (value: unknown) => void = () => {};
    const first = new Promise((resolve) => {
      resolveFirst = resolve;
    });
    createApprovalPreview
      .mockImplementationOnce(() => first)
      .mockResolvedValueOnce(previewWith("c".repeat(64)));

    const { result } = renderHook(() => useReviewSession(context));

    // Fire two builds without awaiting the first.
    let p1: Promise<unknown> = Promise.resolve();
    let p2: Promise<unknown> = Promise.resolve();
    await act(async () => {
      p1 = result.current.build();
      p2 = result.current.build();
    });
    await act(async () => {
      await p2;
    });
    // Now the older request resolves last.
    await act(async () => {
      resolveFirst(previewWith("d".repeat(64)));
      await p1;
    });

    expect(result.current.preview?.payload_hash).toBe("c".repeat(64));
  });

  it("clearMasks empties the hidden list and notifies (A1)", async () => {
    createApprovalPreview.mockResolvedValue(previewWith("a".repeat(64)));
    const { result } = renderHook(() => useReviewSession(context));
    await act(async () => {
      await result.current.hideSelected("hidden phrase", false);
    });
    expect(result.current.extraMasks).toEqual(["hidden phrase"]);
    act(() => result.current.clearMasks("you changed the question"));
    expect(result.current.extraMasks).toEqual([]);
    expect(result.current.notice).toMatch(/Hidden items were cleared/);
  });

  it("drops unmask choices on reset but keeps hidden items", async () => {
    createApprovalPreview.mockResolvedValue(previewWith("a".repeat(64)));
    const { result } = renderHook(() => useReviewSession(context));
    await act(async () => {
      await result.current.hideSelected("hidden phrase", false);
    });
    await act(async () => {
      await result.current.setItemUnmasked("token-1", true);
    });
    act(() => result.current.reset());
    expect(result.current.unmaskIds).toEqual([]);
    await act(async () => {
      await result.current.build();
    });
    expect(createApprovalPreview.mock.calls.at(-1)?.[0].unmask).toEqual([]);
    expect(createApprovalPreview.mock.calls.at(-1)?.[0].extra_masks).toEqual(["hidden phrase"]);
  });

  it("applies an unmask choice to one send only", async () => {
    createApprovalPreview.mockResolvedValue(previewWith("a".repeat(64)));
    const { result } = renderHook(() => useReviewSession(context));
    await act(async () => {
      await result.current.setItemUnmasked("token-1", true);
    });
    await act(async () => {
      await result.current.approve();
    });
    await act(async () => {
      await result.current.execute();
    });
    await act(async () => {
      await result.current.build();
    });
    expect(createApprovalPreview.mock.calls.at(-1)?.[0].unmask).toEqual([]);
    expect(result.current.unmaskIds).toEqual([]);
  });
});
