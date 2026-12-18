import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const invokeMock = vi.fn();
vi.mock("@tauri-apps/api/core", () => ({
  invoke: (...args: unknown[]) => invokeMock(...args),
}));

import { clearCachedToken, getApiToken } from "./token";

beforeEach(() => {
  clearCachedToken();
  invokeMock.mockReset();
  vi.useFakeTimers();
});

afterEach(() => {
  clearCachedToken();
  vi.unstubAllEnvs();
  vi.useRealTimers();
});

describe("getApiToken", () => {
  it("ignores development tokens in packaged builds", async () => {
    vi.stubEnv("DEV", false);
    vi.stubEnv("VITE_AEGIS_TOKEN", "development-only");
    invokeMock.mockResolvedValue("shell-token");
    expect(await getApiToken()).toBe("shell-token");
    expect(invokeMock).toHaveBeenCalledWith("get_api_token");
  });

  it("returns the token from the Tauri shell and caches it", async () => {
    invokeMock.mockResolvedValue("shell-token");
    expect(await getApiToken()).toBe("shell-token");
    expect(await getApiToken()).toBe("shell-token");
    expect(invokeMock).toHaveBeenCalledTimes(1);
  });

  it("retries while the packaged backend is still starting", async () => {
    invokeMock
      .mockRejectedValueOnce(new Error("Backend is not running"))
      .mockResolvedValueOnce("ready-token");
    const pending = getApiToken();
    await vi.advanceTimersByTimeAsync(300);
    expect(await pending).toBe("ready-token");
    expect(invokeMock).toHaveBeenCalledTimes(2);
  });

  it("fails with a clear message when no token is ever available", async () => {
    invokeMock.mockRejectedValue(new Error("Backend is not running"));
    const pending = getApiToken().catch((error: unknown) => error);
    await vi.runAllTimersAsync();
    const error = (await pending) as Error;
    expect(error.message).toMatch(/No AEGIS API token is available/);
  });
});
