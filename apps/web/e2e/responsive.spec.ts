import { expect, test } from "@playwright/test";

test("mobile layout: navigation menu works and pages do not overflow horizontally", async ({ page }) => {
  for (const path of ["/", "/shock-lab", "/portfolio", "/evidence", "/learn"]) {
    await page.goto(path);
    await expect(page.locator("main h1")).toBeVisible();
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    expect(overflow, `horizontal overflow on ${path}`).toBeLessThanOrEqual(1);
  }
  await page.getByRole("button", { name: "Open navigation" }).click();
  const nav = page.getByRole("dialog", { name: "Navigation" });
  await expect(nav).toBeVisible();
  await nav.getByRole("link", { name: "Signal firewall" }).click();
  await expect(page.getByRole("heading", { name: "Signal firewall" })).toBeVisible();
});
