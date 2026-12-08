import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("./token", () => ({
  getApiToken: vi.fn().mockResolvedValue("test-token"),
}));

import { ApiError } from "./api";
import { uploadDocument } from "./documents";

afterEach(() => {
  vi.restoreAllMocks();
});

function documentResponse(overrides: Record<string, unknown> = {}) {
  return {
    id: "doc-1",
    workspace_id: "ws-1",
    original_filename: "spec.txt",
    media_type: "text/plain",
    size_bytes: 12,
    sha256: "a".repeat(64),
    status: "uploaded",
    page_count: null,
    chunk_count: null,
    error_code: null,
    created_at: "2026-12-07T10:00:00Z",
    updated_at: "2026-12-07T10:00:00Z",
    ...overrides,
  };
}

describe("uploadDocument", () => {
  it("posts multipart form data with the token header", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify(documentResponse()), {
        status: 201,
        headers: { "Content-Type": "application/json" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    const file = new File(["hello world"], "spec.txt", { type: "text/plain" });
    const result = await uploadDocument("ws-1", file, true);

    expect(result.id).toBe("doc-1");
    const [url, init] = fetchMock.mock.calls[0];
    expect(String(url)).toContain("/workspaces/ws-1/documents");
    expect(init.method).toBe("POST");
    expect((init.headers as Record<string, string>)["X-AEGIS-Token"]).toBe("test-token");
    // A FormData body lets the browser set the multipart boundary itself.
    expect(init.body).toBeInstanceOf(FormData);
    expect((init.body as FormData).get("allow_duplicate")).toBe("true");
    // The browser's File.type is unreliable, so no declared type is sent; the
    // backend sniffs the real type from bytes.
    expect((init.body as FormData).get("declared_media_type")).toBeNull();
    expect((init.body as FormData).get("file")).toBeInstanceOf(File);
  });

  it("surfaces the server error envelope", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({ error: { code: "conflict", message: "Duplicate" } }),
          { status: 409, headers: { "Content-Type": "application/json" } },
        ),
      ),
    );

    const file = new File(["dup"], "spec.txt", { type: "text/plain" });
    const error = (await uploadDocument("ws-1", file).catch((cause: unknown) => cause)) as ApiError;
    expect(error).toBeInstanceOf(ApiError);
    expect(error.status).toBe(409);
    expect(error.code).toBe("conflict");
  });
});
