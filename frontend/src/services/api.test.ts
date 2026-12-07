import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("./token", () => ({
  getApiToken: vi.fn().mockResolvedValue("test-token"),
}));

import { ApiError, apiRequest } from "./api";

afterEach(() => {
  vi.restoreAllMocks();
});

describe("apiRequest", () => {
  it("adds the local token header and returns parsed JSON", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ items: [], total: 0 }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    const data = await apiRequest<{ total: number }>("/workspaces");
    expect(data.total).toBe(0);
    const [, init] = fetchMock.mock.calls[0];
    expect((init.headers as Record<string, string>)["X-AEGIS-Token"]).toBe("test-token");
  });

  it("surfaces the server error envelope as an ApiError", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify({ error: { code: "not_found", message: "Missing" } }), {
          status: 404,
          headers: { "Content-Type": "application/json" },
        }),
      ),
    );

    await expect(apiRequest("/workspaces/nope")).rejects.toMatchObject({
      status: 404,
      code: "not_found",
      message: "Missing",
    });
  });

  it("reports an unreachable backend as a typed error", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("failed to fetch")));

    const error = (await apiRequest("/workspaces").catch((cause: unknown) => cause)) as ApiError;
    expect(error).toBeInstanceOf(ApiError);
    expect(error.code).toBe("backend_unreachable");
  });
});
