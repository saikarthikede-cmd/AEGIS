import { expect, test } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";

const workspace = {
  id: "ws-test-1",
  name: "Synthetic Test Workspace",
  description: "Synthetic data only",
  mode: "strict_local",
  classification: "internal",
  created_at: "2026-12-07T12:00:00Z",
  updated_at: "2026-12-07T12:00:00Z",
};

const document = {
  id: "doc-test-1",
  workspace_id: workspace.id,
  original_filename: "synthetic.txt",
  media_type: "text/plain",
  size_bytes: 128,
  sha256: "a".repeat(64),
  status: "parsed",
  page_count: null,
  chunk_count: 1,
  error_code: null,
  created_at: "2026-12-07T12:00:00Z",
  updated_at: "2026-12-07T12:00:00Z",
};

const agentItems = [
  {
    name: "architecture_analysis",
    title: "Architecture & Technical Analysis",
    description: "Reviews synthetic architecture context.",
    execution_mode: "manual approval required",
  },
  {
    name: "security_analysis",
    title: "Security Analysis",
    description: "Reviews synthetic security context.",
    execution_mode: "manual approval required",
  },
];

async function mockApi(page: import("@playwright/test").Page) {
  await page.route("**/api/v1/**", async (route) => {
    const url = new URL(route.request().url());
    const path = url.pathname.replace(/^.*\/api\/v1/, "");
    const json = (body: unknown, status = 200) =>
      route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });

    if (path === "/health") {
      return json({
        status: "ok",
        service: "AEGIS",
        version: "1.2.0",
        commit: "test-commit",
        operating_mode: "strict_local",
        uptime_seconds: 42,
        checks: { database: "ok", keyring: "ok" },
      });
    }
    if (path === "/workspaces" && route.request().method() === "GET") {
      return json({ items: [workspace], total: 1 });
    }
    if (path === "/workspaces" && route.request().method() === "POST") {
      return json(workspace, 201);
    }
    if (path === "/egress") return json({ enabled: false, user_controlled: true });
    if (path === "/approvals/desktop-key") return route.fulfill({ status: 204, body: "" });
    if (path === "/approvals/preview") {
      return json({
        approval_id: "approval-1",
        approval_required: true,
        expires_at: "2026-12-17T12:00:00Z",
        provider: "groq",
        model: "test-model",
        agent: "architecture_analysis",
        task: "synthetic review",
        payload_hash: "a".repeat(64),
        payload: '{"messages":[]}',
        source_refs: [],
        policy: {
          decision: "allow",
          allowed: true,
          reason: "all_checks_passed",
          matched_rules: [],
          policy_version: "1",
        },
        egress_enabled: false,
        challenge_b64: "challenge",
        items: [
          { id: "[[AEGIS:TOKEN:" + "a".repeat(32) + "]]", category: "email", label: "Email 1", action: "tokenized", count: 1, can_unmask: true },
          { id: "secret:api_key:1:2", category: "api_key", label: "Api Key 1", action: "redacted", count: 1, can_unmask: false },
        ],
        review: {
          system_message: "Review only the user message.",
          user_message: "Contact [[AEGIS:TOKEN:" + "a".repeat(32) + "]] about the account.",
          items: [],
        },
        unmatched_masks: [],
      });
    }
    if (path.startsWith("/workspaces/") && route.request().method() === "PATCH") {
      return json(workspace);
    }
    if (path === "/agents") return json({ items: agentItems, total: agentItems.length });
    if (path === "/company-terms") {
      return json({ terms: ["Zentrix Logistics"], total: 1, limit: 5000 });
    }
    if (path === "/providers") {
      return json({
        items: [
          {
            name: "groq",
            title: "Groq",
            configured: false,
            egress_enabled: false,
            endpoint: "https://api.groq.com/openai/v1",
            model: "test-model",
            key_prefixes: ["gsk_"],
            data_warning: "Groq: check the current terms.",
          },
          {
            name: "gemini",
            title: "Google Gemini",
            configured: false,
            egress_enabled: false,
            endpoint: "https://generativelanguage.googleapis.com/v1beta/openai",
            model: "gemini-2.0-flash",
            key_prefixes: ["AIza", "AQ."],
            data_warning: "Google Gemini free tier: made-up data only.",
          },
        ],
        total: 2,
        egress_enabled: false,
      });
    }
    if (path === "/providers/groq") {
      return json({
        name: "groq",
        title: "Groq",
        configured: false,
        egress_enabled: false,
        endpoint: "https://api.groq.com/openai/v1",
        model: "test-model",
        key_prefixes: ["gsk_"],
        data_warning: "Groq: check the current terms.",
      });
    }
    if (path === "/audit/verify") return json({ ok: true, first_bad_seq: null, event_count: 1 });
    if (path.startsWith("/audit/events")) {
      return json({
        items: [
          {
            seq: 1,
            id: "event-1",
            occurred_at: "2026-12-07T12:00:00Z",
            event_type: "workspace.created",
            actor: "local_user",
            workspace_id: workspace.id,
            payload: { name: workspace.name },
            prev_hash: "0".repeat(64),
            entry_hash: "1".repeat(64),
          },
        ],
        total: 1,
        limit: 50,
        offset: 0,
      });
    }
    if (path === `/workspaces/${workspace.id}/documents`) {
      return json({ items: [document], total: 1 });
    }
    if (path === `/workspaces/${workspace.id}/documents/${document.id}/content`) {
      return json({
        format_version: 1,
        text: "Synthetic local-only sample text.",
        page_count: null,
        provenance: [],
      });
    }
    if (path === `/workspaces/${workspace.id}/documents/${document.id}/chunks`) {
      return json({
        document_id: document.id,
        chunk_count: 1,
        total: 1,
        items: [
          {
            chunk_id: "chunk-1",
            ordinal: 0,
            text: "Synthetic chunk for local UI verification.",
            char_start: 0,
            char_end: 42,
            page_start: null,
            page_end: null,
            heading_path: [],
            kind: "paragraph",
            token_estimate: 10,
          },
        ],
      });
    }
    if (path === `/workspaces/${workspace.id}/intelligence/model`) {
      return json({ available: false, model_name: "test-model", dimension: 384 });
    }
    if (path === `/workspaces/${workspace.id}/intelligence/search`) {
      return json({ query: "synthetic query", hits: [] });
    }
    if (path === `/workspaces/${workspace.id}/intelligence/context`) {
      return json({
        query: "synthetic query",
        text: "Synthetic assembled context.",
        estimated_tokens: 4,
        source_refs: [],
        included_chunk_ids: [],
        excluded_chunk_ids: [],
      });
    }
    if (path === `/workspaces/${workspace.id}/documents/${document.id}/privacy/scan` ||
        path === `/workspaces/${workspace.id}/documents/${document.id}/privacy/sanitize` ||
        path === `/workspaces/${workspace.id}/documents/${document.id}/privacy/report`) {
      return json({
        document_id: document.id,
        finding_count: 1,
        by_category: { email: 1 },
        findings: [{
          category: "email",
          start: 0,
          end: 20,
          detector: "email",
          confidence: 0.99,
          line: 1,
        }],
        has_secrets: false,
        ...(path.endsWith("/sanitize")
          ? {
              text: "Contact [[AEGIS:TOKEN:deadbeef]] and [REDACTED:aws_access_key]",
              redacted_count: 1,
              tokenized_count: 1,
              replacements: [],
            }
          : {}),
      });
    }
    if (path === `/workspaces/${workspace.id}/documents/${document.id}/privacy/masked-download`) {
      return route.fulfill({
        status: 200,
        headers: {
          "Content-Type": "text/plain; charset=utf-8",
          "Content-Disposition": 'attachment; filename="synthetic.masked.txt"',
          // Mirror the real backend's CORS exposure so the webview can read the
          // server-chosen filename.
          "Access-Control-Allow-Origin": "*",
          "Access-Control-Expose-Headers": "Content-Disposition",
        },
        body: "Contact [[AEGIS:TOKEN:deadbeef]] and [REDACTED:aws_access_key]",
      });
    }
    if (path === `/workspaces/${workspace.id}/tasks`) {
      return json({ items: [], total: 0, limit: 100, offset: 0 });
    }
    if (path === `/workspaces/${workspace.id}/results`) {
      return json({ items: [], total: 0, limit: 100, offset: 0 });
    }
    if (path === "/policies") {
      return json({ policy_version: "1", allowed_providers: ["groq"], allowed_agents: agentItems.map((a) => a.name), default: "deny" });
    }
    // Unimplemented mutations are intentionally fail-closed and local: no real API.
    return json({ error: { code: "not_found", message: `Mock route not found: ${path}` } }, 404);
  });
}

const routes = [
  { path: "/", heading: "Dashboard" },
  { path: "/ask", heading: "Ask" },
  { path: "/workspaces", heading: "Workspaces" },
  { path: "/documents", heading: "Documents" },
  { path: "/intelligence", heading: "Intelligence" },
  { path: "/privacy", heading: "Privacy Center" },
  { path: "/agents", heading: "Agent Manager" },
  { path: "/approvals", heading: "Approval Center" },
  { path: "/tasks", heading: "Task Monitor" },
  { path: "/results", heading: "Results" },
  { path: "/audit", heading: "Audit Center" },
  { path: "/settings", heading: "Settings" },
];

test.beforeEach(async ({ page }) => {
  await mockApi(page);
});

test("all current routes render their implemented screen", async ({ page }) => {
  for (const route of routes) {
    await page.goto(`/#${route.path}`);
    await expect(page.getByRole("heading", { name: route.heading, exact: true })).toBeVisible();
    await expect(page.getByText("Planned for implementation", { exact: false })).toHaveCount(0);
  }
});

test("ask page walks the whole flow with a mocked provider", async ({ page }) => {
  await page.goto("/#/ask");
  await expect(page.getByRole("heading", { name: "1. Add a document" })).toBeVisible();

  // Ask, keep the restrictive default, then build a masked preview.
  await page.getByLabel("Question").fill("What does the synthetic document say?");
  await expect(page.getByText("Sending is off — no network requests")).toBeVisible();
  await page.getByRole("button", { name: "Build masked preview" }).click();
  await expect(page.getByText(/^SHA-256:/)).toBeVisible();
  // The masked message is shown with a category label, never a raw value.
  await expect(page.getByText(/Email 1 · email · tokenized/)).toBeVisible();
  await expect(page.getByText("Secrets can never be shown")).toBeVisible();
  await expect(page.getByRole("button", { name: "Send approved request" })).toBeDisabled();
});


test("documents screen displays an API-backed document and opens its content", async ({ page }) => {
  await page.goto("/#/documents");
  await expect(page.getByText("synthetic.txt").first()).toBeVisible();
  await page.getByRole("button", { name: "View" }).click();
  await expect(page.getByText("Synthetic local-only sample text.")).toBeVisible();
  await expect(page.getByText("Synthetic chunk for local UI verification.")).toBeVisible();
});

test("task and result screens show honest empty states without fabricated work", async ({ page }) => {
  await page.goto("/#/tasks");
  await expect(page.getByText("No execution attempts")).toBeVisible();
  await page.goto("/#/results");
  await expect(page.getByText("No stored results")).toBeVisible();
});

test("audit page reports chain status and metadata event", async ({ page }) => {
  await page.goto("/#/audit");
  await expect(page.getByText("Chain verified")).toBeVisible();
  await expect(page.getByText("workspace.created")).toBeVisible();
});

test("workspace create form sends the chosen mode and classification", async ({ page }) => {
  await page.goto("/#/workspaces");
  await page.getByRole("button", { name: "New workspace" }).click();
  await page.getByPlaceholder("e.g. Payments Platform Review").fill("UI Settings Workspace");

  // Defaults are Local only + Protected; switch to Controlled external + Internal.
  await expect(page.getByLabel("Workspace mode")).toHaveValue("strict_local");
  await expect(page.getByLabel("Classification")).toHaveValue("protected");
  await page.getByLabel("Workspace mode").selectOption("controlled_external");
  await page.getByLabel("Classification").selectOption("internal");

  const [request] = await Promise.all([
    page.waitForRequest(
      (req) => req.url().endsWith("/workspaces") && req.method() === "POST",
    ),
    page.getByRole("button", { name: "Create workspace" }).click(),
  ]);
  expect(request.postDataJSON()).toMatchObject({
    name: "UI Settings Workspace",
    mode: "controlled_external",
    classification: "internal",
  });
});

test("editing a workspace to be less restrictive asks for confirmation", async ({ page }) => {
  await page.goto("/#/workspaces");
  await page.getByRole("button", { name: "Edit settings" }).first().click();
  await page.getByLabel("Workspace mode").selectOption("controlled_external");
  await page.getByRole("button", { name: "Save settings" }).click();

  const dialog = page.getByRole("dialog");
  await expect(dialog).toBeVisible();
  await expect(dialog).toContainText("less restrictive");
  await dialog.getByRole("button", { name: "Cancel" }).click();
  await expect(dialog).toHaveCount(0);
});

test("approval center states sending is off and shows the test-build warning", async ({ page }) => {
  await page.goto("/#/approvals");
  await expect(page.getByText("Test build: use made-up data only.")).toBeVisible();
  await expect(page.getByText("Sending is off — no network requests")).toBeVisible();
});

test("settings offers the sending switch, build identity and provider list", async ({ page }) => {
  await page.goto("/#/settings");
  await expect(page.getByRole("button", { name: /Turn sending on/ })).toBeVisible();
  await expect(page.getByRole("heading", { name: "About this build" })).toBeVisible();
  await expect(page.getByText("1.2.0", { exact: true })).toBeVisible();
  await expect(page.getByText("test-commit", { exact: true })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Groq" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Google Gemini" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Company words" })).toBeVisible();
  await expect(page.getByText("Zentrix Logistics")).toBeVisible();
});

test("privacy center sanitizes and offers a masked download", async ({ page }) => {
  await page.goto("/#/privacy");
  await page.getByRole("button", { name: /Scan for sensitive content/ }).click();
  await page.getByRole("button", { name: /Sanitize/ }).first().click();
  await expect(page.getByText("Sanitized output")).toBeVisible();

  const [download] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("button", { name: /Download masked copy/ }).click(),
  ]);
  expect(download.suggestedFilename()).toBe("synthetic.masked.txt");
});

test("workspace delete dialog manages keyboard focus and Escape", async ({ page }) => {
  await page.goto("/#/workspaces");
  const deleteButton = page.getByRole("button", { name: "Delete" }).first();
  await deleteButton.focus();
  await deleteButton.click();

  const dialog = page.getByRole("dialog");
  await expect(dialog).toBeVisible();
  const cancel = dialog.getByRole("button", { name: "Cancel" });
  await expect(cancel).toBeFocused();

  await page.keyboard.press("Escape");
  await expect(dialog).toHaveCount(0);
  await expect(deleteButton).toBeFocused();
});

test("primary pages have no axe WCAG 2.1/2.2 A/AA violations", async ({ page }) => {
  for (const path of ["/", "/ask", "/workspaces", "/documents", "/intelligence", "/privacy", "/agents", "/approvals", "/tasks", "/results", "/audit", "/settings"]) {
    await page.goto(`/#${path}`);
    await page.waitForLoadState("domcontentloaded");
    const results = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
      .analyze();
    expect(results.violations, `axe violations on ${path}`).toEqual([]);
  }
});
