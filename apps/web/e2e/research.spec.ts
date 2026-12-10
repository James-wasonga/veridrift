import { expect, test, type Page } from "@playwright/test";

// Against a deployment with REQUIRE_AUTH=true, set E2E_ACCESS_KEY (an admin key: the organiser-signing test
// needs it) in the environment of the test run. It is placed in the tab's sessionStorage exactly as the
// Access key dialog would, and is never written to the repository or the frontend bundle.
test.beforeEach(async ({ page }) => {
  const key = process.env.E2E_ACCESS_KEY;
  if (key) await page.addInitScript((k) => window.sessionStorage.setItem("veridrift.accessKey", k), key);
});

async function waitForIdleRun(page: Page) {
  // Wait until no run is queued/running (the workspace is polled by the UI too).
  await expect
    .poll(async () => (await (await page.request.get("/api/v1/workspace")).json()).latest_run?.status, { timeout: 200_000, intervals: [2000] })
    .toMatch(/completed|failed/);
}

test("research run from the overview completes and populates forecasts", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Research Overview" })).toBeVisible();
  await waitForIdleRun(page);
  await page.getByRole("button", { name: "Run Research" }).click();
  await expect(page.getByRole("progressbar", { name: "Run progress" })).toBeVisible({ timeout: 15_000 });
  await waitForIdleRun(page);
  const ws = await (await page.request.get("/api/v1/workspace")).json();
  expect(ws.latest_run.status).toBe("completed");
  await page.reload();
  const table = page.getByRole("region", { name: "Company forecasts" });
  await expect(table.getByRole("row")).toHaveCount(25); // header + 24 companies
  await expect(table.getByRole("columnheader", { name: /Calibrated probability/ })).toBeVisible();
  for (const kpi of ["Companies Analysed", "Verified Evidence", "Signal Firewall", "Risk Checks"]) await expect(page.getByText(kpi, { exact: true }).first()).toBeVisible();
  await expect(page.getByRole("heading", { name: "Paper Portfolio Performance" })).toBeVisible();
  expect(errors).toEqual([]);
});

test("citation drawer opens the exact source passage with the quote highlighted", async ({ page }) => {
  await page.goto("/companies/SYN-A01");
  await expect(page.getByRole("heading", { name: "SYN-A01" })).toBeVisible();
  const chip = page.getByRole("button", { name: /Open source evidence CL/ }).first();
  await chip.click();
  const drawer = page.getByRole("dialog", { name: "Source evidence" });
  await expect(drawer).toBeVisible();
  await expect(drawer.locator("mark.evidence").first()).toBeVisible();
  await expect(drawer.getByText(/citation verified/).first()).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(drawer).toBeHidden();
});

test("council shows the five roles with model status", async ({ page }) => {
  await page.goto("/council?company=SYN-A02");
  for (const r of ["Bull", "Bear", "Quant", "Forensic", "Judge"]) await expect(page.getByRole("tab", { name: r })).toBeVisible();
  await page.getByRole("tab", { name: "Bear" }).click();
  await expect(page.getByText(/validation passed|validation failed/).first()).toBeVisible();
});

test("judge form: poisoned item is rejected and leaves baseline unchanged", async ({ page }) => {
  await page.goto("/shock-lab");
  await page.getByRole("button", { name: "Poisoned document" }).click();
  await page.getByRole("button", { name: "Submit and rerun analysis" }).click();
  await expect(page.getByText("Rejected by the Signal Firewall — baseline unchanged")).toBeVisible({ timeout: 120_000 });
  await expect(page.getByText("No probabilities changed").or(page.getByText("Allocations unchanged")).first()).toBeVisible();
});

test("judge form: signed organiser scenario is accepted and compared with the baseline", async ({ page }) => {
  await page.goto("/shock-lab");
  await page.getByRole("button", { name: "Organiser rate cut" }).click();
  await page.getByText("Organiser scenario metadata").click();
  await page.getByRole("button", { name: "Sign as organiser (admin key)" }).click();
  await expect(page.getByText("signed", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Submit and rerun analysis" }).click();
  await expect(page.getByText("Accepted — scenario analysed in an isolated branch")).toBeVisible({ timeout: 180_000 });
  await expect(page.getByRole("region", { name: "Probability comparison" })).toBeVisible();
});

test("exports and ledger verification work from the evaluation page", async ({ page }) => {
  await page.goto("/evaluation");
  await expect(page.getByRole("heading", { name: "Evaluation & ledger" })).toBeVisible();
  const href = await page.getByRole("link", { name: "Export run (JSON)" }).getAttribute("href");
  const res = await page.request.get(href!);
  expect(res.ok()).toBeTruthy();
  const body = await res.json();
  expect(body.forecasts.length).toBeGreaterThan(0);
  expect(body.manifest.commitment.hash).toMatch(/^[0-9a-f]{64}$/);
  await page.getByRole("button", { name: "Verify hash chain" }).click();
  await expect(page.getByText(/chain valid/)).toBeVisible();
  await page.getByRole("button", { name: "Run tamper demonstration" }).click();
  await expect(page.getByText(/after: INVALID/)).toBeVisible();
});

test("every screen renders without client errors", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(`${page.url()}: ${e.message}`));
  for (const path of ["/", "/companies", "/companies/SYN-B01", "/council", "/evidence", "/firewall", "/shock-lab", "/portfolio", "/evaluation", "/data", "/learn"]) {
    await page.goto(path);
    await expect(page.locator("main h1")).toBeVisible();
  }
  await page.goto("/learn");
  await page.getByRole("button", { name: "हिंदी" }).click();
  await expect(page.getByRole("heading", { name: "शुरुआती मोड" })).toBeVisible();
  expect(errors).toEqual([]);
});

test("signals table filters by company code and sorts by probability", async ({ page }) => {
  await page.goto("/");
  const table = page.getByRole("region", { name: "Company forecasts" });
  await expect(table.getByRole("row")).toHaveCount(25);
  // default sort: calibrated probability, descending
  const probs = await table.locator("tbody tr td:nth-child(3)").allInnerTexts();
  const values = probs.map((t) => parseFloat(t)).filter((v) => !Number.isNaN(v));
  expect(values).toEqual([...values].sort((a, b) => b - a));
  await page.getByLabel("Search company code").fill("SYN-A0");
  await expect(table.getByRole("row")).toHaveCount(9); // header + SYN-A01..A08
  await page.getByLabel("Search company code").fill("no-such-company");
  await expect(page.getByText("No companies match these filters")).toBeVisible();
});

test("offline API shows an explicit offline state with retry, never stale or simulated data", async ({ page }) => {
  // Simulate the Next.js proxy failing to reach the API (plain-text 500, as Next returns).
  await page.route("**/api/v1/workspace", (r) => r.fulfill({ status: 500, contentType: "text/plain", body: "Internal Server Error" }));
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "The research service is offline" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Retry connection" })).toBeVisible();
  await expect(page.getByText("API offline")).toBeVisible();
  await expect(page.getByRole("button", { name: "Run Research" })).toBeDisabled();
  await expect(page.getByRole("region", { name: "Company forecasts" })).toHaveCount(0);
  await page.unroute("**/api/v1/workspace");
  await page.getByRole("button", { name: "Retry connection" }).click();
  await expect(page.getByText("API online")).toBeVisible();
});

test("theme toggle switches and persists across reloads", async ({ page }) => {
  await page.goto("/portfolio");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await page.getByRole("button", { name: "Switch to light theme" }).click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  await page.getByRole("button", { name: "Switch to dark theme" }).click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
});

test("dataset upload rejects a non-zip file before sending it", async ({ page }) => {
  await page.goto("/data");
  await expect(page.getByRole("heading", { name: "Dataset & Ingestion" })).toBeVisible();
  await page.locator('input[type="file"]').setInputFiles({ name: "notes.txt", mimeType: "text/plain", buffer: Buffer.from("not a dataset") });
  await expect(page.getByText(/is not a \.zip archive/)).toBeVisible();
  await expect(page.getByRole("button", { name: "Upload and import" })).toBeDisabled();
});
