import { describe, expect, it } from "vitest";
import {
  classificationLabel,
  documentStatusLabel,
  formatBytes,
  formatDate,
  formatDateTime,
  isLessRestrictive,
  modeLabel,
} from "./format";

describe("modeLabel", () => {
  it("maps known modes to display labels", () => {
    expect(modeLabel("strict_local")).toBe("Strict Local");
    expect(modeLabel("controlled_external")).toBe("Controlled External");
  });

  it("falls back to Unknown for missing or unrecognised modes", () => {
    expect(modeLabel(undefined)).toBe("Unknown");
    expect(modeLabel("something_else")).toBe("Unknown");
  });
});

describe("formatDate", () => {
  it("formats an ISO date string", () => {
    expect(formatDate("2026-12-03T10:00:00Z")).toMatch(/2026/);
  });

  it("returns the original value when unparseable", () => {
    expect(formatDate("not-a-date")).toBe("not-a-date");
  });
});

describe("formatDateTime", () => {
  it("includes date and time", () => {
    expect(formatDateTime("2026-12-03T10:00:00Z")).toMatch(/2026/);
  });

  it("returns the original value when unparseable", () => {
    expect(formatDateTime("nope")).toBe("nope");
  });
});

describe("formatBytes", () => {
  it("scales byte counts", () => {
    expect(formatBytes(512)).toBe("512 B");
    expect(formatBytes(2048)).toBe("2.0 KB");
    expect(formatBytes(5 * 1024 * 1024)).toBe("5.0 MB");
  });

  it("rejects invalid input", () => {
    expect(formatBytes(-1)).toBe("—");
    expect(formatBytes(Number.NaN)).toBe("—");
  });
});

describe("documentStatusLabel", () => {
  it("maps statuses to display labels", () => {
    expect(documentStatusLabel("uploaded")).toBe("Uploaded");
    expect(documentStatusLabel("parsed")).toBe("Parsed");
    expect(documentStatusLabel("failed")).toBe("Failed");
    expect(documentStatusLabel("other")).toBe("Unknown");
  });
});

describe("classificationLabel", () => {
  it("maps classifications to display labels", () => {
    expect(classificationLabel("protected")).toBe("Protected");
    expect(classificationLabel("internal")).toBe("Internal");
    expect(classificationLabel("public")).toBe("Public");
    expect(classificationLabel(undefined)).toBe("Unknown");
  });
});

describe("isLessRestrictive", () => {
  it("flags switching to controlled external as less restrictive", () => {
    expect(
      isLessRestrictive(
        { mode: "strict_local", classification: "protected" },
        { mode: "controlled_external", classification: "protected" },
      ),
    ).toBe(true);
  });

  it("flags lowering the classification as less restrictive", () => {
    expect(
      isLessRestrictive(
        { mode: "strict_local", classification: "protected" },
        { mode: "strict_local", classification: "internal" },
      ),
    ).toBe(true);
    expect(
      isLessRestrictive(
        { mode: "strict_local", classification: "internal" },
        { mode: "strict_local", classification: "public" },
      ),
    ).toBe(true);
  });

  it("does not flag tightening or no-op changes", () => {
    expect(
      isLessRestrictive(
        { mode: "controlled_external", classification: "public" },
        { mode: "strict_local", classification: "protected" },
      ),
    ).toBe(false);
    expect(
      isLessRestrictive(
        { mode: "strict_local", classification: "internal" },
        { mode: "strict_local", classification: "protected" },
      ),
    ).toBe(false);
    expect(
      isLessRestrictive(
        { mode: "strict_local", classification: "internal" },
        { mode: "strict_local", classification: "internal" },
      ),
    ).toBe(false);
  });
});
