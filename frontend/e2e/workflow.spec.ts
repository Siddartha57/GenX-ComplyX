/**
 * The full ComplyX workflow in a real browser, in the order a demo would run it.
 * Tests are serial: each builds on the data the previous one created.
 */
import { expect, test } from "@playwright/test";
import path from "node:path";
import fs from "node:fs";
import { failOnConsoleErrors, loginAs, PDFS, SAMPLES, shot, switchUser, toast, usernameOf } from "./helpers";

test.describe.configure({ mode: "serial" });
failOnConsoleErrors();
test.beforeEach(({ page }) => loginAs(page, "priya"));     // the compliance officer, unless a test switches

test("first run: officer loads the policy handbook and control register", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByText("Load the policy handbook and control register")).toBeVisible();
  await page.getByRole("button", { name: "Load reference data" }).click();
  await expect(toast(page)).toContainText("Loaded 7 policies (21 sections), 12 controls");
  await expect(page.getByText("Load the policy handbook and control register")).toBeHidden();
});

test("ingest 4 sample circulars with the live agent pipeline", async ({ page }) => {
  for (const [i, pdf] of PDFS.entries()) {
    await page.goto("/ingest");
    await page.getByTestId("file-input").setInputFiles(path.join(SAMPLES, pdf));
    await expect(page.getByText(pdf)).toBeVisible();                         // file picked
    await page.getByRole("button", { name: /Upload & analyse/ }).click();
    await expect(page.getByRole("heading", { name: "Analysis complete" })).toBeVisible({ timeout: 45_000 });
    for (const agent of ["Ingestion Agent", "Obligation Extraction Agent", "Citation Verifier", "Mapping & Gap Agent", "Drafting Agent"])
      await expect(page.locator(".pipeline-step.done", { hasText: agent })).toBeVisible();
    await expect(page.getByText(/\d+\/\d+ citations verified/)).toBeVisible();
    await expect(page.getByText(/action items? drafted - sent to Review Queue/)).toBeVisible();
    if (i === 1) await shot(page, "desktop-02-ingest-pipeline");
  }
});

test("duplicate and invalid uploads are explained to the user", async ({ page }) => {
  await page.goto("/ingest");
  await page.getByTestId("file-input").setInputFiles(path.join(SAMPLES, PDFS[0]));
  await page.getByRole("button", { name: /Upload & analyse/ }).click();
  await expect(page.getByText("This circular was already ingested", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Open existing circular" })).toBeVisible();

  await page.getByTestId("file-input").setInputFiles({ name: "notes.txt", mimeType: "text/plain", buffer: Buffer.from("hello") });
  await expect(page.getByText("PDF files only")).toBeVisible();

  await expect(page.getByText("From regulator URL")).toHaveCount(0);     // URL ingestion was removed
});

test("circulars: list, search, open detail, jump from obligation to source clause", async ({ page }) => {
  await page.goto("/circulars");
  await expect(page.locator("tbody tr")).toHaveCount(4);
  await page.getByLabel("Search circulars").fill("kyc");
  await expect(page.locator("tbody tr")).toHaveCount(1);
  await page.getByLabel("Search circulars").fill("");
  await page.getByLabel("Regulator").selectOption("SEBI");
  await expect(page.locator("tbody tr")).toHaveCount(1);
  await page.locator("tbody tr").first().click();

  await expect(page.getByRole("heading", { name: /Cybersecurity and Cyber Resilience Framework/ })).toBeVisible();
  await expect(page.getByText("Plain-language summary")).toBeVisible();
  await expect(page.locator(".clause.highlight").first()).toBeVisible();
  const cards = page.locator(".obligation-card");
  await expect(cards).toHaveCount(5);
  await cards.nth(1).click();
  await expect(page.locator(".clause.selected")).toHaveCount(1);
  await expect(cards.nth(1).getByText("✓ Citation verified")).toBeVisible();
  await shot(page, "desktop-03-circular-detail");
});

test("review queue: pagination, approve, reject (comment required), edit & approve", async ({ page }) => {
  await page.goto("/review");
  const count = page.locator(".review-count b");
  await expect(count).toHaveText("21");
  await expect(page.locator(".finding-list > button")).toHaveCount(8);
  await page.getByRole("button", { name: "Next page" }).click();
  await expect(page.locator(".finding-list .pagination")).toContainText("2 / 3");
  await page.getByRole("button", { name: "Previous page" }).click();

  // full review panel for the first (most severe) finding
  await page.locator(".finding-list > button").first().click();
  for (const s of ["Regulatory source", "Extracted obligation", "Mapping", "Gap analysis", "AI-drafted actions"])
    await expect(page.locator(".section-title h3", { hasText: s })).toBeVisible();
  await expect(page.getByText("✓ Citation verified").first()).toBeVisible();
  await shot(page, "desktop-04-review-panel");

  // approve
  await page.getByRole("button", { name: "Approve", exact: true }).click();
  await expect(toast(page)).toContainText("approved");
  await expect(count).toHaveText("20");

  // reject needs a comment
  await page.getByRole("button", { name: "Reject" }).click();
  await expect(page.getByText("Comment is required to reject")).toBeVisible();
  await page.getByLabel("Review comment").fill("Duplicate of a broader finding");
  await page.getByRole("button", { name: "Reject" }).click();
  await expect(toast(page)).toContainText("rejected");
  await expect(count).toHaveText("19");

  // edit & approve: change severity and the first action's due date
  await page.getByRole("button", { name: "Edit & Approve" }).click();
  await page.locator(".edit-grid label", { hasText: "Severity" }).locator("select").selectOption("high");
  const due = page.locator(".action-draft input[type=date]").first();
  if (await due.count()) await due.fill("2026-12-31");
  await page.getByRole("button", { name: "Save & Approve" }).click();
  await expect(toast(page)).toContainText("edited & approved");
  await expect(count).toHaveText("18");

  // the decided findings are visible under their status, with the decision recorded
  await page.getByLabel("Review status").selectOption("rejected");
  await expect(page.locator(".finding-list > button")).toHaveCount(1);
  await page.locator(".finding-list > button").first().click();
  await expect(page.locator(".decision-done")).toContainText("Duplicate of a broader finding");
});

test("control owners can see findings but cannot decide on them", async ({ page }) => {
  await page.goto("/review");
  await switchUser(page, "rahul");
  await page.locator(".finding-list > button").first().click();
  await expect(page.getByText("Only a compliance officer can approve, edit or reject findings")).toBeVisible();
  await expect(page.getByRole("button", { name: "Approve", exact: true })).toHaveCount(0);
  await expect(page.getByRole("link", { name: "Ingest Circulars" })).toHaveCount(0);
});

test("action items: officer moves cards by status menu and by drag & drop", async ({ page }) => {
  await page.goto("/actions");
  const openCol = page.locator('section[aria-label="Open"]');
  const doneCol = page.locator('section[aria-label="Done"]');
  await expect(openCol.locator(".task-card").first()).toBeVisible();
  const openCount = await openCol.locator(".task-card").count();
  expect(openCount).toBeGreaterThanOrEqual(2);

  // 1) status menu
  const first = openCol.locator(".task-card").first();
  const code1 = (await first.getAttribute("data-testid"))!;
  await first.getByRole("combobox").selectOption("in_progress");
  await expect(toast(page)).toContainText("moved to In Progress");
  await expect(page.locator('section[aria-label="In Progress"]').getByTestId(code1)).toBeVisible();

  // 2) drag & drop from Open to Done
  const card = openCol.locator(".task-card").first();
  const code2 = (await card.getAttribute("data-testid"))!;
  const from = (await card.locator(".task-meta").boundingBox())!;
  const to = (await doneCol.boundingBox())!;
  await page.mouse.move(from.x + 20, from.y + 5);
  await page.mouse.down();
  await page.mouse.move(from.x + 40, from.y + 20, { steps: 5 });
  await page.mouse.move(to.x + to.width / 2, to.y + 120, { steps: 15 });
  await page.mouse.up();
  await expect(toast(page)).toContainText("moved to Done");
  await expect(doneCol.getByTestId(code2)).toBeVisible();

  // card detail drawer with redline
  await doneCol.getByTestId(code2).locator("h3 button").click();
  await expect(page.getByRole("dialog")).toContainText("Owner & deadline");
  await shot(page, "desktop-05-action-drawer");
  await page.keyboard.press("Escape");

  // invalid transition is explained, not sent
  await doneCol.getByTestId(code2).getByRole("combobox").selectOption("open");
  await expect(toast(page)).toContainText("Can't move from Done to Open");
  await shot(page, "desktop-06-kanban");
});

test("control owner view shows only their own tasks", async ({ page }) => {
  await page.goto("/actions");
  const ownerOf = page.locator(".task-card .task-meta .avatar");
  await expect(ownerOf.first()).toBeVisible();
  const owner = (await ownerOf.first().getAttribute("title"))!;
  await switchUser(page, usernameOf(owner));
  await expect(page.locator(".role-banner")).toContainText("open actions from approved regulatory findings");
  await expect(page.locator(".user strong")).toHaveText(owner);
  const owners = await ownerOf.evaluateAll((els) => els.map((e) => e.getAttribute("title")));
  expect(owners.length).toBeGreaterThan(0);
  expect(new Set(owners)).toEqual(new Set([owner]));
});

test("audit trail: human decisions with before/after, pagination, CSV export", async ({ page }) => {
  await page.goto("/audit");
  await expect(page.locator(".audit-row").first()).toBeVisible();
  await expect(page.locator(".pagination")).toContainText(/Showing 1–15 of \d+/);
  await page.getByRole("button", { name: "Next page" }).click();
  await expect(page.locator(".pagination")).toContainText("Showing 16–30");

  await page.getByLabel("Actor type").selectOption("human");
  await expect(page.locator(".audit-row .pill.ai")).toHaveCount(0);
  await page.getByLabel("Action").selectOption("edited");
  await page.locator(".audit-row").first().click();
  await expect(page.locator(".audit-diff")).toContainText("BEFORE");
  await expect(page.locator(".audit-diff")).toContainText("AFTER");
  await shot(page, "desktop-07-audit");

  // the export is fetched with the login token, then saved as a file
  const [download] = await Promise.all([page.waitForEvent("download"),
    page.getByRole("button", { name: "Export CSV" }).click()]);
  expect(download.suggestedFilename()).toMatch(/\.csv$/);
  const csv = fs.readFileSync((await download.path())!, "utf-8");
  expect(csv).toContain("timestamp_utc");
  expect(csv).toContain("edited");
  expect(csv).not.toContain(",ai,");                          // the filters were applied
});

test("policies: handbook, draft policy, traceability, paginated control register", async ({ page }) => {
  await page.goto("/policies");
  await expect(page.locator(".policy-card")).toHaveCount(7);
  await expect(page.locator(".policy-card", { hasText: "AI-POL-06" })).toContainText("Draft");
  await page.locator(".policy-card", { hasText: "IS-POL-07" }).click();
  await expect(page.getByRole("dialog")).toContainText("Mapped regulatory clauses");
  await shot(page, "desktop-08-traceability");
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toHaveCount(0);

  await page.getByRole("tab", { name: "Control Register" }).click();
  await expect(page.locator("tbody tr")).toHaveCount(8);
  await expect(page.locator(".pagination")).toContainText("Showing 1–8 of 12");
  await page.getByRole("button", { name: "Next page" }).click();
  await expect(page.locator("tbody tr")).toHaveCount(4);
  await page.getByLabel("Search controls").fill("SIEM");
  await expect(page.locator("tbody tr")).toHaveCount(2);
});

test("employee: only the policy assistant, grounded answers, escalation", async ({ page }) => {
  await page.goto("/");
  await switchUser(page, "karan");
  await expect(page).toHaveURL(/\/ask$/);
  await expect(page.locator("nav a")).toHaveCount(1);
  await page.getByLabel("Your question").fill("hi");
  await page.getByRole("button", { name: "Send" }).click();                 // too short: explained, not ignored
  await expect(page.locator(".ask-hint")).toContainText("at least 5 characters");
  await page.getByLabel("Your question").fill("");
  await page.getByRole("button", { name: "Can we store customer data in Google Sheets?" }).click();
  const answer = page.locator(".ai-msg").last();
  await expect(answer.locator(".pill").first()).toHaveText("No");
  await expect(answer.locator(".citation", { hasText: "DP-POL-03 §4.1" })).toBeVisible();
  await expect(answer).not.toContainText("AI-POL-06");

  await page.getByLabel("Your question").fill("What is the office canteen menu on Fridays?");
  await page.keyboard.press("Enter");
  await expect(page.locator(".ai-msg").last()).toContainText("Not covered");
  await page.getByRole("button", { name: "Raise to Compliance" }).click();
  await expect(page.locator(".ai-msg").last()).toContainText("Sent to the Compliance team");
  await shot(page, "desktop-09-ask-policy");
});

test("global search and dashboard reflect everything above", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("Search").fill("VAPT");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name: "Results for “VAPT”" })).toBeVisible();
  await expect(page.locator(".result-row").first()).toBeVisible();

  await page.goto("/");
  const kpi = (label: string) => page.locator(".kpi", { hasText: label }).locator("strong");
  await expect(kpi("Pending review")).toHaveText("18");
  await expect(page.locator(".bell")).toContainText("18 pending reviews");
  await expect(page.locator("nav a", { hasText: "Review Queue" }).locator("b")).toHaveText("18");
  await expect(page.locator(".dashboard-grid.lower tbody tr").first()).toBeVisible();
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(overflow, "dashboard must not scroll sideways on desktop").toBeLessThanOrEqual(1);
  await shot(page, "desktop-01-dashboard");
  await page.locator(".kpi", { hasText: "Critical gaps" }).click();
  await expect(page).toHaveURL(/severity=critical/);
});
