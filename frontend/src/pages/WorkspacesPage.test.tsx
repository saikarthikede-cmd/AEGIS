import { afterEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";

const apiRequest = vi.fn();

vi.mock("../services/api", () => ({
  ApiError: class ApiError extends Error {},
  apiRequest: (...args: unknown[]) => apiRequest(...args),
}));

import { WorkspacesPage } from "./WorkspacesPage";

function workspace(overrides: Record<string, unknown> = {}) {
  return {
    id: "ws-1",
    name: "Payments Review",
    description: "PCI scope",
    mode: "strict_local",
    classification: "protected",
    created_at: "2026-12-07T12:00:00Z",
    updated_at: "2026-12-07T12:00:00Z",
    ...overrides,
  };
}

afterEach(() => {
  vi.clearAllMocks();
});

describe("WorkspacesPage settings", () => {
  it("creates a workspace with the chosen mode and classification", async () => {
    apiRequest.mockImplementation((path: string, init?: RequestInit) => {
      if (path === "/workspaces" && (!init || init.method === undefined)) {
        return Promise.resolve({ items: [], total: 0 });
      }
      if (path === "/workspaces" && init?.method === "POST") {
        return Promise.resolve(workspace({ mode: "controlled_external", classification: "internal" }));
      }
      throw new Error(`unexpected ${path}`);
    });

    render(<WorkspacesPage />);
    await screen.findByText("No workspaces");

    fireEvent.click(screen.getByRole("button", { name: /New workspace/ }));
    fireEvent.change(screen.getByPlaceholderText("e.g. Payments Platform Review"), {
      target: { value: "Payments Review" },
    });
    fireEvent.change(screen.getByLabelText("Workspace mode"), {
      target: { value: "controlled_external" },
    });
    fireEvent.change(screen.getByLabelText("Classification"), {
      target: { value: "internal" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Create workspace" }));

    await waitFor(() => {
      const post = apiRequest.mock.calls.find(
        ([, init]) => (init as RequestInit | undefined)?.method === "POST",
      );
      expect(post).toBeTruthy();
      expect(JSON.parse((post![1] as RequestInit).body as string)).toMatchObject({
        name: "Payments Review",
        mode: "controlled_external",
        classification: "internal",
      });
    });
  });

  it("edits settings with a PATCH body, confirming when less restrictive", async () => {
    const existing = workspace({ mode: "strict_local", classification: "protected" });
    apiRequest.mockImplementation((path: string, init?: RequestInit) => {
      if (path === "/workspaces" && (!init || init.method === undefined)) {
        return Promise.resolve({ items: [existing], total: 1 });
      }
      if (path === "/workspaces/ws-1" && init?.method === "PATCH") {
        return Promise.resolve(workspace({ mode: "controlled_external", classification: "internal" }));
      }
      throw new Error(`unexpected ${path}`);
    });

    render(<WorkspacesPage />);
    await screen.findByText("Payments Review");

    fireEvent.click(screen.getByRole("button", { name: "Edit settings" }));
    fireEvent.change(screen.getByLabelText("Workspace mode"), {
      target: { value: "controlled_external" },
    });
    fireEvent.change(screen.getByLabelText("Classification"), {
      target: { value: "internal" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save settings" }));

    // Loosening both knobs must be confirmed before the PATCH is sent.
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(
      apiRequest.mock.calls.some(
        ([, init]) => (init as RequestInit | undefined)?.method === "PATCH",
      ),
    ).toBe(false);

    fireEvent.click(screen.getByRole("button", { name: "Save changes" }));

    await waitFor(() => {
      const patch = apiRequest.mock.calls.find(
        ([, init]) => (init as RequestInit | undefined)?.method === "PATCH",
      );
      expect(patch).toBeTruthy();
      expect(patch![0]).toBe("/workspaces/ws-1");
      expect(JSON.parse((patch![1] as RequestInit).body as string)).toEqual({
        mode: "controlled_external",
        classification: "internal",
      });
    });
  });

  it("does not confirm when the change is not less restrictive", async () => {
    const existing = workspace({ mode: "controlled_external", classification: "internal" });
    apiRequest.mockImplementation((path: string, init?: RequestInit) => {
      if (path === "/workspaces" && (!init || init.method === undefined)) {
        return Promise.resolve({ items: [existing], total: 1 });
      }
      if (path === "/workspaces/ws-1" && init?.method === "PATCH") {
        return Promise.resolve(workspace({ mode: "strict_local", classification: "protected" }));
      }
      throw new Error(`unexpected ${path}`);
    });

    render(<WorkspacesPage />);
    await screen.findByText("Payments Review");

    fireEvent.click(screen.getByRole("button", { name: "Edit settings" }));
    fireEvent.change(screen.getByLabelText("Workspace mode"), {
      target: { value: "strict_local" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save settings" }));

    await waitFor(() => {
      expect(
        apiRequest.mock.calls.some(
          ([, init]) => (init as RequestInit | undefined)?.method === "PATCH",
        ),
      ).toBe(true);
    });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });
});
