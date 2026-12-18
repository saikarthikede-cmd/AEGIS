import { afterEach, describe, expect, it, vi } from "vitest";

const apiRequest = vi.fn();
const invoke = vi.fn();
vi.mock("./api", () => ({ apiRequest: (...args: unknown[]) => apiRequest(...args) }));
vi.mock("@tauri-apps/api/core", () => ({
  isTauri: () => true,
  invoke: (...args: unknown[]) => invoke(...args),
}));

import { disableEgress, enableEgress, getEgressStatus } from "./egress";

afterEach(() => vi.clearAllMocks());

describe("egress control", () => {
  it("reads the current sending status", async () => {
    apiRequest.mockResolvedValue({ enabled: false, user_controlled: true });
    expect((await getEgressStatus()).enabled).toBe(false);
    expect(apiRequest).toHaveBeenCalledWith("/egress");
  });

  it("enables sending via a signed challenge", async () => {
    apiRequest
      .mockResolvedValueOnce({ challenge_b64: "Y2hhbGxlbmdl" })
      .mockResolvedValueOnce({ enabled: true, user_controlled: true });
    invoke.mockResolvedValue("c2ln");

    const status = await enableEgress();
    expect(status.enabled).toBe(true);
    expect(invoke).toHaveBeenCalledWith("sign_egress_challenge", { challengeB64: "Y2hhbGxlbmdl" });
    const enableCall = apiRequest.mock.calls.find(([path]) => path === "/egress/enable");
    expect(JSON.parse((enableCall![1] as RequestInit).body as string)).toEqual({
      signature_b64: "c2ln",
    });
  });

  it("disables sending without a signature", async () => {
    apiRequest.mockResolvedValue({ enabled: false, user_controlled: true });
    const status = await disableEgress();
    expect(status.enabled).toBe(false);
    expect(invoke).not.toHaveBeenCalled();
    expect(apiRequest).toHaveBeenCalledWith("/egress/disable", { method: "POST" });
  });
});
