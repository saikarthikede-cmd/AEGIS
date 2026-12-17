import { describe, expect, it } from "vitest";
import { denialGuidance, EXECUTION_TIMEOUT_MESSAGE, sendingStatus } from "./approvalMessages";

describe("execution timeout message", () => {
  it("warns that a request may have been sent and names the recovery pages", () => {
    expect(EXECUTION_TIMEOUT_MESSAGE).toMatch(/may have been sent/i);
    expect(EXECUTION_TIMEOUT_MESSAGE).toContain("Task Monitor");
    expect(EXECUTION_TIMEOUT_MESSAGE).toContain("Results");
  });
});

describe("sendingStatus", () => {
  it("reports disabled egress and the administrator next step", () => {
    const status = sendingStatus(false);
    expect(status.label).toBe("Disabled");
    expect(status.description).toContain("administrator");
  });

  it("reports enabled egress and still requires signed approval", () => {
    const status = sendingStatus(true);
    expect(status.label).toBe("Enabled");
    expect(status.description).toContain("signed approval");
  });

  it("fails closed in wording when status is unavailable", () => {
    expect(sendingStatus(null).label).toBe("Unknown");
    expect(sendingStatus(undefined).description).toContain("Could not read");
  });
});

describe("denialGuidance", () => {
  it("explains a protected classification and links to Workspaces", () => {
    const guidance = denialGuidance("protected_content_not_disclosable");
    expect(guidance).not.toBeNull();
    expect(guidance?.sentence).toMatch(/never sent/i);
    expect(guidance?.linkPath).toBe("/workspaces");
  });

  it("explains an unavailable index and links to Intelligence", () => {
    const guidance = denialGuidance("workspace_index_unavailable");
    expect(guidance?.linkPath).toBe("/intelligence");
  });

  it("explains a missing embedding model and links to Intelligence", () => {
    const guidance = denialGuidance("embedding_model_unavailable");
    expect(guidance?.linkPath).toBe("/intelligence");
  });

  it("explains empty content and links to Intelligence", () => {
    const guidance = denialGuidance("no_matching_content");
    expect(guidance?.linkPath).toBe("/intelligence");
  });

  it("explains the cumulative limit and links to the Audit Center", () => {
    const guidance = denialGuidance("cumulative_disclosure_limit_exceeded");
    expect(guidance?.linkPath).toBe("/audit");
  });

  it("returns null for unknown or missing reasons", () => {
    expect(denialGuidance("something_new")).toBeNull();
    expect(denialGuidance(undefined)).toBeNull();
  });
});
