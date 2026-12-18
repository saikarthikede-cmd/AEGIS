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
