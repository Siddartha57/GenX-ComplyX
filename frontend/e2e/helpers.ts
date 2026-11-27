import { expect, type Page, test } from "@playwright/test";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

export const SAMPLES = path.resolve(import.meta.dirname, "../../data/circulars");
export const PDFS = ["01_rbi_kyc_amendment.pdf", "02_rbi_cyber_incident_reporting.pdf", "03_sebi_cscrf.pdf", "04_dpdp_breach_consent.pdf"];
export const SHOTS = process.env.SHOTS ?? path.join(os.tmpdir(), "complyx-shots");
export const API = "http://localhost:8001";        // the test backend started by playwright.config.ts
fs.mkdirSync(SHOTS, { recursive: true });

// 400/401/403/409/422 responses are expected in some tests (wrong password, duplicate upload, validation).
const EXPECTED = /Failed to load resource: the server responded with a status of (400|401|403|409|422)/;

/** Fail any test that produces a browser console error or an uncaught exception. */
export function failOnConsoleErrors() {
  let errors: string[] = [];
  test.beforeEach(({ page }) => {
    errors = [];
    page.on("console", (m) => { if (m.type() === "error" && !EXPECTED.test(m.text())) errors.push(m.text()); });
    page.on("pageerror", (e) => errors.push(`pageerror: ${e.message}`));
  });
  test.afterEach(() => expect(errors, `browser errors:\n${errors.join("\n")}`).toEqual([]));
}

type Role = "officer" | "owner" | "employee";
/** Demo accounts created by the backend on start-up (backend/app/services/seed.py). */
export const ACCOUNTS: Record<string, { password: string; role: Role; name: string }> = {
  priya: { password: "Priya@123", role: "officer", name: "Priya Menon" },
  rahul: { password: "Rahul@123", role: "owner", name: "Rahul Verma" },
  anita: { password: "Anita@123", role: "owner", name: "Anita Rao" },
  suresh: { password: "Suresh@123", role: "owner", name: "Suresh Iyer" },
  meera: { password: "Meera@123", role: "owner", name: "Meera Shah" },
  karan: { password: "Karan@123", role: "employee", name: "Karan Mehta" },
};
export const usernameOf = (name: string) => Object.keys(ACCOUNTS).find((u) => ACCOUNTS[u].name === name)!;

/**
 * Log in through the API and put the token where the app keeps it, before any page loads.
 * (The login screen itself is tested in auth.spec.ts.) Calling it again switches user.
 */
export async function loginAs(page: Page, username: string) {
  const a = ACCOUNTS[username];
  const res = await page.request.post(`${API}/auth/login`, { data: { username, password: a.password, role: a.role } });
  expect(res.status(), `login as ${username}`).toBe(200);
  const r = await res.json();
  await page.addInitScript((v) => localStorage.setItem("complyx.auth", JSON.stringify(v)),
    { token: r.access_token, expiresAt: r.expires_at, user: r.user });
}

/** Switch to another user on the current page (like signing out and in as them). */
export async function switchUser(page: Page, username: string) {
  await loginAs(page, username);
  await page.reload();
  await expect(page.getByTestId("current-user")).toContainText(ACCOUNTS[username].name);
}

/** Use the real login form: slide to the role, type the credentials, submit. */
export async function loginWithForm(page: Page, username: string, password: string, roleLabel: string) {
  await page.getByRole("radio", { name: roleLabel }).click();
  await page.getByLabel("Username").fill(username);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: /^Sign in as/ }).click();
}

export async function shot(page: Page, name: string) {
  await page.screenshot({ path: path.join(SHOTS, `${name}.png`), fullPage: true });
}

export const toast = (page: Page) => page.locator(".toast");
