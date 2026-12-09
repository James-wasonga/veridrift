import { expect, test, type Page } from "@playwright/test";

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
  await expect(page.getByRole("heading", { name: "Research overview" })).toBeVisible();
  await waitForIdleRun(page);
  await page.getByRole("button", { name: "Start research run" }).click();
  await expect(page.getByRole("progressbar", { name: "Run progress" })).toBeVisible({ timeout: 15_000 });
  await waitForIdleRun(page);
  const ws = await (await page.request.get("/api/v1/workspace")).json();
  expect(ws.latest_run.status).toBe("completed");
  await page.reload();
  const table = page.getByRole("region", { name: "Company forecasts" });
  await expect(table.getByRole("row")).toHaveCount(25); // header + 24 companies
  await expect(page.getByText("P(beats benchmark)")).toBeVisible();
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
