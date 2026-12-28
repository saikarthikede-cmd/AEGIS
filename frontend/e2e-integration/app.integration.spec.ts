import { expect, test } from "@playwright/test";

// Real backend integration: no API mocking. Exercises the workspace -> upload ->
// parse -> privacy scan path the UI drives, so UI/backend contract drift (e.g. a
// rejected multipart field) fails here. Synthetic content only; egress disabled.
// There is exactly one workspace, which the Documents/Privacy pages auto-select.

test("workspace → upload → parse → privacy scan works against the real API", async ({
  page,
}) => {
  await page.goto("/#/workspaces");

  // Create a workspace through the UI, choosing an internal, controlled-external
  // workspace entirely from the screen (the v1.1 T2 flow).
  await page.getByRole("button", { name: "New workspace" }).click();
  await page.getByPlaceholder("e.g. Payments Platform Review").fill("Integration WS");
  await page.getByLabel("Workspace mode").selectOption("controlled_external");
  await page.getByLabel("Classification").selectOption("internal");
  await page.getByRole("button", { name: "Create workspace" }).click();
  await expect(page.getByText("Integration WS").first()).toBeVisible();
  await expect(page.getByText("Controlled External").first()).toBeVisible();
  await expect(page.getByText("Internal").first()).toBeVisible();

  // Upload a text document from the Documents screen (real multipart POST).
  // mimeType "" reproduces the browser behaviour that previously caused a 415.
  await page.goto("/#/documents");
  await page.setInputFiles("#document-upload", {
    name: "notes.md",
    mimeType: "",
    buffer: Buffer.from(
      "# Title\nSynthetic integration content with alice@example.com and AKIAIOSFODNN7EXAMPLE.",
    ),
  });
  await page.getByRole("button", { name: "Upload" }).click();

  // The uploaded row appears (this is the assertion that would have caught the
  // upload 415 regression). Scope to the table to avoid the notice text.
  const row = page.getByRole("row", { name: /notes\.md/ });
  await expect(row).toBeVisible();
  await expect(row.getByText("Uploaded")).toBeVisible();

  // Parse it; confirm the real API returned the parsed state before checking UI refresh.
  const [parseResponse] = await Promise.all([
    page.waitForResponse(
      (response) => response.url().includes("/parse") && response.request().method() === "POST",
    ),
    row.getByRole("button", { name: "Parse" }).click(),
  ]);
  expect(parseResponse.status()).toBe(200);
  expect((await parseResponse.json()).status).toBe("parsed");
  await expect(page.getByRole("row", { name: /notes\.md/ }).getByText("Parsed")).toBeVisible();

  // Privacy screen loads documents on mount. Refresh explicitly to avoid a
  // race between the route transition and the real backend's parsed-state read.
  await page.goto("/#/privacy");
  await page.getByRole("button", { name: "Refresh" }).click();
  const parsedDocument = page.getByRole("combobox", { name: "Parsed document" });
  await expect(parsedDocument).toContainText("notes.md");
  await page.getByRole("button", { name: /Scan for sensitive content/ }).click();
  await expect(page.getByText(/findings/)).toBeVisible();

  // Sanitize, then download the masked copy from the REAL backend. This proves
  // the sanitized text round-trips and the server-chosen filename is reachable
  // by the webview (the CORS Content-Disposition exposure fix).
  await page.getByRole("button", { name: /Sanitize/ }).first().click();
  await expect(page.getByText("Sanitized output")).toBeVisible();
  // The raw values from the source must not appear in the sanitized view.
  await expect(page.getByText("alice@example.com")).toHaveCount(0);

  const [download] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("button", { name: /Download masked copy/ }).click(),
  ]);
  expect(download.suggestedFilename()).toBe("notes.masked.txt");
  const stream = await download.createReadStream();
  const chunks: Buffer[] = [];
  for await (const chunk of stream) chunks.push(chunk as Buffer);
  const body = Buffer.concat(chunks).toString("utf-8");
  expect(body).toContain("[[AEGIS:TOKEN:");
  expect(body).toContain("[REDACTED:aws_access_key]");
  expect(body).not.toContain("alice@example.com");
  expect(body).not.toContain("AKIAIOSFODNN7EXAMPLE");
});

// The D8 Ask page driven against the REAL backend. This proves the one-screen
// flow up to the review step: create workspace → upload → parse → index → ask →
// destination confirmation → masked preview, with real retrieval and masking and
// no network. The native approval and send require the Tauri shell, so they are
// covered by the mocked browser E2E and the clean-PC test, not here. Synthetic
// content only.
test("ask page builds a real masked preview against the real API", async ({ page }) => {
  test.setTimeout(120_000);
  await page.goto("/#/ask");
  await expect(page.getByRole("heading", { name: "1. Add a document" })).toBeVisible();

  // Create a workspace from the page (starts Local only · Protected).
  await page.getByLabel("New workspace name").fill("Ask Integration WS");
  await page.getByRole("button", { name: "Create" }).click();
  await expect(page.getByText("Local only · Protected", { exact: false }).first()).toBeVisible();

  // Add a document; parsing and indexing start automatically.
  await page.setInputFiles("#ask-document-upload", {
    name: "ask-notes.txt",
    mimeType: "text/plain",
    buffer: Buffer.from(
      "Synthetic Ask note. Escalate to Asha Verma. Contact alice@example.com. Key AKIAIOSFODNN7EXAMPLE.",
    ),
  });
  await expect(page.getByText(/parsed and indexed/)).toBeVisible({ timeout: 90_000 });

  // Ask, then allow AI review (confirmation required before loosening policy).
  await page.getByLabel("Question").fill("Who should be contacted about this note?");
  await page.getByRole("button", { name: /Allow AI review of this content/ }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toContainText("Controlled external");
  await dialog.getByRole("button", { name: "Allow AI review" }).click();

  // Build the masked preview from the REAL backend; raw values must not appear.
  await page.getByRole("button", { name: "Build masked preview" }).click();
  await expect(page.getByText(/^SHA-256:/)).toBeVisible({ timeout: 60_000 });
  const review = page.getByRole("heading", { name: "4. Review before sending" })
    .locator("xpath=ancestor::div[1]");
  await expect(review).toContainText("[[AEGIS:TOKEN:");
  const reviewText = await review.innerText();
  expect(reviewText).not.toContain("alice@example.com");
  expect(reviewText).not.toContain("AKIAIOSFODNN7EXAMPLE");
  expect(reviewText).toContain("Secrets can never be shown");
});

// Full API-level integration against the REAL backend with the test-only mocked
// provider transport: preview → Tauri-style Ed25519 approval → execute → restored
// answer. This is the automated stand-in for the native approval/send steps the
// clean-PC test performs by hand. No network: the mock transport never opens a
// socket. Synthetic content only.
test("approve, send and restore run end to end with the mocked provider", async ({ request }) => {
  test.setTimeout(120_000);
  const API = "http://127.0.0.1:8799/api/v1";
  const TOKEN = "e2e-integration-token-0123456789abcdef";
  const headers = { "X-AEGIS-Token": TOKEN };

  const workspace = await (
    await request.post(`${API}/workspaces`, {
      headers,
      data: { name: "Ask Send WS", mode: "controlled_external", classification: "internal" },
    })
  ).json();

  const upload = await request.post(`${API}/workspaces/${workspace.id}/documents`, {
    headers,
    multipart: {
      file: {
        name: "ask-send.txt",
        mimeType: "text/plain",
        buffer: Buffer.from(
          "Synthetic note. Escalate to Asha Verma. Contact alice@example.com for the review.",
        ),
      },
    },
  });
  const document = await upload.json();
  expect((await request.post(
    `${API}/workspaces/${workspace.id}/documents/${document.id}/parse`,
    { headers },
  )).status()).toBe(200);
  expect((await request.post(
    `${API}/workspaces/${workspace.id}/intelligence/index`,
    { headers },
  )).status()).toBe(200);

  // Store a throwaway key for the mocked provider (never a real key).
  expect((await request.put(`${API}/providers/groq/credential`, {
    headers,
    data: { api_key: "gsk_synthetic_integration_key_not_real" },
  })).status()).toBe(204);

  // Register a desktop approval key (as the Tauri shell does) and preview.
  const { generateKeyPairSync, sign } = await import("node:crypto");
  const { publicKey, privateKey } = generateKeyPairSync("ed25519");
  const rawPublic = publicKey.export({ type: "spki", format: "der" }).subarray(-32);
  expect((await request.post(`${API}/approvals/desktop-key`, {
    headers,
    data: { public_key: rawPublic.toString("base64") },
  })).status()).toBe(204);

  const preview = await (
    await request.post(`${API}/approvals/preview`, {
      headers,
      data: {
        workspace_id: workspace.id,
        query: "Who should be contacted about this note?",
        provider: "groq",
        agent: "architecture_analysis",
        task: "integration review",
      },
    })
  ).json();
  expect(preview.approval_required).toBe(true);
  expect(preview.payload).not.toContain("alice@example.com");

  const challenge = Buffer.from(preview.challenge_b64, "base64");
  const signature = sign(null, challenge, privateKey).toString("base64");
  expect((await request.post(`${API}/approvals/${preview.approval_id}/approve`, {
    headers,
    data: { signature_b64: signature },
  })).status()).toBe(200);

  const execution = await (
    await request.post(`${API}/approvals/${preview.approval_id}/execute`, { headers })
  ).json();
  expect(execution.result_id).toBeTruthy();

  const result = await (
    await request.get(
      `${API}/workspaces/${workspace.id}/results/${execution.result_id}?restore=true`,
      { headers },
    )
  ).json();
  expect(result.status).toBe("suggested");
  // The answer references a complete payload token, so restore resolves it to the
  // real local value while the stored text stays masked.
  expect(result.restored_text).toContain("alice@example.com");
  expect(result.text).not.toContain("alice@example.com");
});
