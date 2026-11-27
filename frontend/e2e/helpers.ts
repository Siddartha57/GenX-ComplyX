import { expect, type Page, test } from "@playwright/test";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

export const SAMPLES = path.resolve(import.meta.dirname, "../../data/circulars");
export const PDFS = ["01_rbi_kyc_amendment.pdf", "02_rbi_cyber_incident_reporting.pdf", "03_sebi_cscrf.pdf", "04_dpdp_breach_consent.pdf"];
export const SHOTS = process.env.SHOTS ?? path.join(os.tmpdir(), "complyx-shots");
fs.mkdirSync(SHOTS, { recursive: true });

// 409/422 responses are expected in some tests (duplicate upload, validation) - Chrome logs them.
const EXPECTED = /Failed to load resource: the server responded with a status of (409|422)/;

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

export async function setRole(page: Page, role: "Compliance Officer" | "Control Owner" | "Employee") {
  await page.getByLabel("Role").selectOption({ label: role });
}

export async function shot(page: Page, name: string) {
  await page.screenshot({ path: path.join(SHOTS, `${name}.png`), fullPage: true });
}

export const toast = (page: Page) => page.locator(".toast");
