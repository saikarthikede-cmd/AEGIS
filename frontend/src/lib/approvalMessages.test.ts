import { describe, expect, it } from "vitest";
import { denialGuidance } from "./approvalMessages";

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
