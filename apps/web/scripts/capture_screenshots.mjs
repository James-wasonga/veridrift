// Usage (from apps/web, with API :8000 and web :3000 running):  node scripts/capture_screenshots.mjs ../../docs/screenshots [only-name]
import { chromium } from "@playwright/test";

const out = process.argv[2] ?? "../../docs/screenshots";
const base = process.env.BASE_URL ?? "http://localhost:3000";
const browser = await chromium.launch({ channel: process.env.PW_CHANNEL ?? "chrome" });
const page = await (await browser.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
const only = process.argv[3];
const shot = async (name, full = true) => { if (only && name !== only) return; await page.evaluate(() => window.scrollTo(0, 0)); await page.waitForTimeout(900); await page.screenshot({ path: `${out}/${name}.png`, fullPage: full }); };
const go = async (p) => { await page.goto(base + p, { waitUntil: "networkidle" }); };

await go("/"); await shot("01-overview");
await go("/companies/SYN-A01"); await shot("02-company");
await page.getByRole("button", { name: /Open source evidence CL/ }).first().click();
await page.getByRole("dialog", { name: "Source evidence" }).waitFor(); await shot("03-citation-drawer", false);
await go("/council?company=SYN-A02"); await shot("04-council");
await go("/evidence"); await shot("05-evidence");
await go("/firewall"); await shot("06-firewall");
await go("/shock-lab");
await page.getByRole("button", { name: "Poisoned document" }).click();
await page.getByRole("button", { name: "Submit and rerun analysis" }).click();
await page.getByText("Rejected by the Signal Firewall — baseline unchanged").waitFor({ timeout: 120000 }); await shot("07-shock-rejected");
await go("/shock-lab");
await page.getByRole("button", { name: "Organiser rate cut" }).click();
await page.getByText("Organiser scenario metadata").click();
await page.getByRole("button", { name: "Sign as organiser (admin key)" }).click();
await page.getByRole("button", { name: "Submit and rerun analysis" }).click();
await page.getByText("Accepted — scenario analysed in an isolated branch").waitFor({ timeout: 180000 });
await page.getByRole("region", { name: "Probability comparison" }).waitFor(); await shot("08-shock-accepted");
await go("/portfolio"); await shot("09-portfolio");
await go("/evaluation"); await shot("10-evaluation");
await go("/learn"); await page.getByRole("button", { name: "हिंदी" }).click(); await shot("11-learn-hindi");
const m = await (await browser.newContext({ viewport: { width: 412, height: 915 }, isMobile: true, hasTouch: true, deviceScaleFactor: 2 })).newPage();
await m.goto(base + "/", { waitUntil: "networkidle" }); await m.waitForTimeout(900); await m.screenshot({ path: `${out}/12-mobile-overview.png`, fullPage: false });
await browser.close();
console.log("saved to", out);
