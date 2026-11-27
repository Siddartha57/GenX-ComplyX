/**
 * Responsive checks on a phone viewport (Pixel 7), run after the desktop workflow so every
 * screen has real data: no horizontal page scrolling, mobile menu works, key actions reachable.
 */
import { expect, test } from "@playwright/test";
import { failOnConsoleErrors, setRole, shot } from "./helpers";

test.describe.configure({ mode: "serial" });
failOnConsoleErrors();

const PAGES = [
  ["/", "dashboard"], ["/ingest", "ingest"], ["/circulars", "circulars"], ["/circulars/1", "circular-detail"],
  ["/review", "review"], ["/actions", "actions"], ["/policies", "policies"], ["/audit", "audit"], ["/ask", "ask"],
] as const;

for (const [url, name] of PAGES) {
  test(`mobile: ${name} fits the screen`, async ({ page }) => {
    await page.goto(url);
    await page.waitForLoadState("networkidle");
    await expect(page.locator("main")).not.toContainText("Something went wrong");
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    expect(overflow, `page is ${overflow}px wider than the screen`).toBeLessThanOrEqual(1);
    await shot(page, `mobile-${name}`);
  });
}

test("mobile: hamburger menu opens the sidebar and navigates", async ({ page }) => {
  await page.goto("/");
  const sidebar = page.locator(".sidebar");
  await expect(sidebar).not.toHaveClass(/open/);
  await page.getByRole("button", { name: "Open menu" }).click();
  await expect(sidebar).toHaveClass(/open/);
  await page.getByRole("link", { name: "Circulars", exact: true }).click();
  await expect(page).toHaveURL(/\/circulars$/);
  await expect(sidebar).not.toHaveClass(/open/);
});

test("mobile: officer can review a finding end to end", async ({ page }) => {
  await page.goto("/review");
  await page.locator(".finding-list > button").first().click();
  const approve = page.getByRole("button", { name: "Approve", exact: true });
  await approve.scrollIntoViewIfNeeded();
  await expect(approve).toBeVisible();
  await approve.click();
  await expect(page.locator(".toast")).toContainText("approved");
});

test("mobile: employee assistant works", async ({ page }) => {
  await page.goto("/");
  await setRole(page, "Employee");
  await page.getByLabel("Your question").fill("How fast must we report a data breach?");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.locator(".ai-msg").last().locator(".citation").first()).toBeVisible();
});
