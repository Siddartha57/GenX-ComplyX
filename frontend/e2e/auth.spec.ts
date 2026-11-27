/**
 * Login with the role slider, role-based menus and page access, sign out, session expiry,
 * and the officer's Users screen. Runs before workflow.spec.ts (alphabetical), on an empty DB.
 */
import { expect, test } from "@playwright/test";
import { failOnConsoleErrors, loginAs, loginWithForm, shot, toast } from "./helpers";

test.describe.configure({ mode: "serial" });
failOnConsoleErrors();

const navLinks = (page: import("@playwright/test").Page) => page.locator("nav a span");

test("not logged in: every page sends you to the login page, then back where you were", async ({ page }) => {
  await page.goto("/audit");
  await expect(page).toHaveURL(/\/login$/);
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
  await shot(page, "desktop-00-login");
  await loginWithForm(page, "priya", "Priya@123", "Compliance Officer");
  await expect(page).toHaveURL(/\/audit$/);
  await expect(page.getByTestId("current-user")).toContainText("Priya Menon");
});

test("role slider: choose a role with click or arrow keys; demo accounts fill the form", async ({ page }) => {
  await page.goto("/login");
  const officer = page.getByRole("radio", { name: "Compliance Officer" });
  await expect(officer).toHaveAttribute("aria-checked", "true");
  await officer.focus();
  await page.keyboard.press("ArrowRight");
  await expect(page.getByRole("radio", { name: "Control Owner" })).toHaveAttribute("aria-checked", "true");
  await expect(page.locator(".role-hint")).toContainText("action items assigned to you");
  await expect(page.locator(".demo-chip")).toHaveCount(4);                 // four control owners
  await page.keyboard.press("ArrowRight");
  await expect(page.getByRole("radio", { name: "Employee" })).toHaveAttribute("aria-checked", "true");
  await expect(page.locator(".demo-chip")).toHaveCount(1);
  await expect(page.getByRole("button", { name: "Sign in as Employee" })).toBeVisible();

  await page.locator(".demo-chip").click();
  await expect(page.getByLabel("Username")).toHaveValue("karan");
  await page.getByRole("button", { name: "Sign in as Employee" }).click();
  await expect(page).toHaveURL(/\/ask$/);
});

test("wrong password or wrong role on the slider is explained", async ({ page }) => {
  await page.goto("/login");
  await loginWithForm(page, "priya", "nope", "Compliance Officer");
  await expect(page.getByRole("alert")).toHaveText("Incorrect username or password");
  await loginWithForm(page, "priya", "Priya@123", "Employee");
  await expect(page.getByRole("alert")).toContainText('This is a Compliance Officer account - select "Compliance Officer" on the slider');
  await expect(page).toHaveURL(/\/login$/);
  await page.getByRole("button", { name: "Show password" }).click();
  await expect(page.getByLabel("Password", { exact: true })).toHaveAttribute("type", "text");
});

test("each role sees only its own menu, and other pages redirect to its home", async ({ page }) => {
  await loginAs(page, "priya");
  await page.goto("/");
  await expect(navLinks(page)).toHaveText(["Dashboard", "Ingest Circulars", "Circulars", "Review Queue",
    "Action Items", "Policies & Controls", "Audit Trail", "Ask Policy", "Users"]);

  await loginAs(page, "rahul");
  await page.goto("/");
  await expect(navLinks(page)).toHaveText(["Dashboard", "Circulars", "Review Queue", "Action Items",
    "Policies & Controls", "Audit Trail", "Ask Policy"]);
  await page.goto("/ingest");
  await expect(page).toHaveURL(/\/actions$/);
  await page.goto("/users");
  await expect(page).toHaveURL(/\/actions$/);

  await loginAs(page, "karan");
  await page.goto("/review");
  await expect(page).toHaveURL(/\/ask$/);
  await expect(navLinks(page)).toHaveText(["Ask Policy"]);
  await expect(page.getByLabel("Search")).toHaveCount(0);
  await page.goto("/search?q=kyc");
  await expect(page).toHaveURL(/\/ask$/);
});

test("login survives a refresh; sign out ends it", async ({ page }) => {
  await page.goto("/login");
  await loginWithForm(page, "anita", "Anita@123", "Control Owner");
  await expect(page).toHaveURL(/\/actions$/);
  await page.reload();
  await expect(page.getByTestId("current-user")).toContainText("Anita Rao");
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page).toHaveURL(/\/login$/);
  await page.goto("/actions");
  await expect(page).toHaveURL(/\/login$/);
});

test("an invalid or revoked token logs you out with a message", async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("complyx.auth", JSON.stringify({
    token: "forged.token.value", expiresAt: new Date(Date.now() + 3600_000).toISOString(),
    user: { id: 1, name: "Priya Menon", role: "officer", department: "Compliance", username: "priya", is_active: true },
  })));
  await page.goto("/");
  await expect(page).toHaveURL(/\/login$/);
  await expect(page.locator(".notice")).toContainText("Your session has ended");
});

test("officer adds a user, who can then sign in with their role", async ({ page }) => {
  await loginAs(page, "priya");
  await page.goto("/users");
  await expect(page.locator("tbody tr")).toHaveCount(6);
  await page.getByRole("button", { name: "Add user" }).click();
  const drawer = page.getByRole("dialog");
  await drawer.getByLabel("Full name").fill("Neha Kapoor");
  await drawer.getByLabel("Username").fill("neha");
  await drawer.getByLabel("Role").selectOption("owner");
  await drawer.getByLabel("Department").fill("Treasury");
  await drawer.getByLabel("Starting password").fill("short");
  await drawer.getByRole("button", { name: "Create user" }).click();
  await expect(drawer.getByRole("alert")).toContainText("at least 8 characters");
  await drawer.getByLabel("Starting password").fill("Treasury#2026");
  await drawer.getByRole("button", { name: "Create user" }).click();
  await expect(toast(page)).toContainText("Neha Kapoor can now sign in as Control Owner");
  await expect(page.locator("tbody tr")).toHaveCount(7);

  // officers can't lock themselves out
  await page.getByTestId("user-priya").click();
  await expect(page.getByRole("dialog").getByLabel("Account active")).toBeDisabled();
  await page.keyboard.press("Escape");

  // reset another user's password
  await page.getByTestId("user-meera").click();
  await page.getByRole("dialog").getByLabel("Reset password").fill("Meera#2026!");
  await page.getByRole("dialog").getByRole("button", { name: "Save changes" }).click();
  await expect(toast(page)).toContainText("Meera Shah updated");
  await shot(page, "desktop-10-users");

  await page.getByRole("button", { name: "Sign out" }).click();
  await loginWithForm(page, "neha", "Treasury#2026", "Control Owner");
  await expect(page).toHaveURL(/\/actions$/);
  await expect(page.getByTestId("current-user")).toContainText("Neha Kapoor");
  await page.getByRole("button", { name: "Sign out" }).click();
  await loginWithForm(page, "meera", "Meera#2026!", "Control Owner");
  await expect(page.getByTestId("current-user")).toContainText("Meera Shah");
});

test("profile: clicking your name opens your profile, for every role", async ({ page }) => {
  for (const [username, name, role, section] of [
    ["priya", "Priya Menon", "Compliance Officer", "Your work"],
    ["rahul", "Rahul Verma", "Control Owner", "Your action items"],
    ["karan", "Karan Mehta", "Employee", "Your shortcut"],
  ] as const) {
    await loginAs(page, username);
    await page.goto(username === "karan" ? "/ask" : "/");
    await page.getByTestId("current-user").click();
    await expect(page).toHaveURL(/\/profile$/);
    await expect(page.locator(".profile-id h2")).toHaveText(name);
    await expect(page.locator(".profile-id .pill")).toHaveText(role);
    await expect(page.locator(".profile-facts")).toContainText(username);
    await expect(page.getByRole("heading", { name: `What you can do as ${role}` })).toBeVisible();
    await expect(page.getByRole("heading", { name: section })).toBeVisible();
  }
  await shot(page, "desktop-11-profile-employee");
});

test("profile: change your own password, then sign in with it", async ({ page }) => {
  await page.goto("/login");
  await loginWithForm(page, "neha", "Treasury#2026", "Control Owner");      // user created in the test above
  await page.getByTestId("current-user").click();
  await page.getByLabel("Current password").fill("wrong-password");
  await page.getByLabel(/^New password/).fill("Treasury#2027");
  await page.getByLabel("Confirm new password").fill("Treasury#2027");
  await page.getByRole("button", { name: "Change password" }).click();
  await expect(page.getByRole("alert")).toHaveText("Your current password is incorrect");
  await page.getByLabel("Current password").fill("Treasury#2026");
  await page.getByLabel("Confirm new password").fill("Treasury#2028");
  await page.getByRole("button", { name: "Change password" }).click();
  await expect(page.getByRole("alert")).toHaveText("The new passwords don't match.");
  await page.getByLabel("Confirm new password").fill("Treasury#2027");
  await page.getByRole("button", { name: "Change password" }).click();
  await expect(toast(page)).toContainText("Password changed");
  await shot(page, "desktop-12-profile-owner");

  await page.getByRole("button", { name: "Sign out" }).first().click();
  await loginWithForm(page, "neha", "Treasury#2026", "Control Owner");
  await expect(page.getByRole("alert")).toHaveText("Incorrect username or password");
  await loginWithForm(page, "neha", "Treasury#2027", "Control Owner");
  await expect(page.getByTestId("current-user")).toContainText("Neha Kapoor");
});
