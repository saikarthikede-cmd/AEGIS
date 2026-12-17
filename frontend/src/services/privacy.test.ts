import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("./token", () => ({
  getApiToken: vi.fn().mockResolvedValue("test-token"),
}));

import { ApiError } from "./api";
import { downloadMaskedDocument } from "./privacy";

afterEach(() => {
  vi.restoreAllMocks();
});

describe("downloadMaskedDocument", () => {
  it("requests the masked copy with the token and triggers a download", async () => {
    vi.useFakeTimers();
    const blob = new Blob(["[REDACTED:aws_access_key] and [[AEGIS:TOKEN:abc]]"], {
      type: "text/plain",
    });
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(blob, {
        status: 200,
        headers: {
          "Content-Type": "text/plain; charset=utf-8",
          "Content-Disposition": 'attachment; filename="notes.masked.txt"',
        },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);
    const createObjectURL = vi.fn().mockReturnValue("blob:mock");
    const revokeObjectURL = vi.fn();
    vi.stubGlobal("URL", { createObjectURL, revokeObjectURL });
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});

    await downloadMaskedDocument("ws-1", "doc-1");

    const [url, init] = fetchMock.mock.calls[0];
    expect(String(url)).toContain("/workspaces/ws-1/documents/doc-1/privacy/masked-download");
    expect((init.headers as Record<string, string>)["X-AEGIS-Token"]).toBe("test-token");
    expect(createObjectURL).toHaveBeenCalledTimes(1);
    expect(click).toHaveBeenCalledTimes(1);
    // The object URL is revoked only after the browser had time to start the
    // download; it is not revoked synchronously.
    expect(revokeObjectURL).not.toHaveBeenCalled();
    vi.advanceTimersByTime(10_000);
    expect(revokeObjectURL).toHaveBeenCalledWith("blob:mock");
    vi.useRealTimers();
  });

  it("surfaces the server error envelope", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            error: { code: "sanitized_content_not_found", message: "Not sanitized" },
          }),
          { status: 409, headers: { "Content-Type": "application/json" } },
        ),
      ),
    );

    const error = (await downloadMaskedDocument("ws-1", "doc-1").catch(
      (cause: unknown) => cause,
    )) as ApiError;
    expect(error).toBeInstanceOf(ApiError);
    expect(error.status).toBe(409);
    expect(error.code).toBe("sanitized_content_not_found");
  });
});
