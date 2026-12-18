import { afterEach, describe, expect, it, vi } from "vitest";

const apiRequest = vi.fn();
vi.mock("./api", () => ({ apiRequest: (...args: unknown[]) => apiRequest(...args) }));

import { parseDocument } from "./documents";
import { buildIndex } from "./intelligence";

afterEach(() => vi.clearAllMocks());

describe("long-running local operations", () => {
  it("allows 120 seconds for document parsing", async () => {
    apiRequest.mockResolvedValue({});
    await parseDocument("ws-1", "doc-1");
    expect(apiRequest.mock.calls[0][2]).toBe(120_000);
  });

  it("allows 120 seconds for index building", async () => {
    apiRequest.mockResolvedValue({});
    await buildIndex("ws-1");
    expect(apiRequest.mock.calls[0][2]).toBe(120_000);
  });
});
