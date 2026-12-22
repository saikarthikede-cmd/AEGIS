import { afterEach, describe, expect, it, vi } from "vitest";

const apiRequest = vi.fn();
vi.mock("./api", () => ({ apiRequest: (...args: unknown[]) => apiRequest(...args) }));

import {
  addCompanyTerms,
  importCompanyTerms,
  listCompanyTerms,
  removeCompanyTerms,
} from "./companyTerms";

afterEach(() => vi.clearAllMocks());

describe("company terms service", () => {
  it("lists terms", async () => {
    apiRequest.mockResolvedValue({ terms: ["Acme Corp"], total: 1, limit: 5000 });
    const result = await listCompanyTerms();
    expect(result.total).toBe(1);
    expect(apiRequest).toHaveBeenCalledWith("/company-terms");
  });

  it("adds terms with a JSON body", async () => {
    apiRequest.mockResolvedValue({ terms: ["Acme Corp"], total: 1, limit: 5000 });
    await addCompanyTerms(["Acme Corp"]);
    const call = apiRequest.mock.calls.find(([path]) => path === "/company-terms");
    expect(call).toBeTruthy();
    expect(JSON.parse((call![1] as RequestInit).body as string)).toEqual({
      terms: ["Acme Corp"],
    });
  });

  it("removes terms", async () => {
    apiRequest.mockResolvedValue({ terms: [], total: 0, limit: 5000 });
    await removeCompanyTerms(["Acme Corp"]);
    expect(apiRequest).toHaveBeenCalledWith("/company-terms/remove", expect.anything());
  });

  it("imports a pasted list and surfaces skip counts", async () => {
    apiRequest.mockResolvedValue({
      terms: ["A", "B"],
      total: 2,
      limit: 5000,
      added: 2,
      removed: 0,
      skipped: 1,
      skip_reasons: { duplicate: 1 },
      approvals_cancelled: 3,
    });
    const result = await importCompanyTerms("A\nB\n");
    expect(result.total).toBe(2);
    expect(result.skipped).toBe(1);
    expect(result.skip_reasons).toEqual({ duplicate: 1 });
    expect(result.approvals_cancelled).toBe(3);
    const call = apiRequest.mock.calls.find(([path]) => path === "/company-terms/import");
    expect(JSON.parse((call![1] as RequestInit).body as string)).toEqual({ text: "A\nB\n" });
  });
});
