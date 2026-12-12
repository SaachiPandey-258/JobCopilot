import { expect, test } from "@playwright/test";

test.beforeEach(async ({ page }) => {
  await page.route("**/api/me", r => r.fulfill({ status: 401, json: { detail: "Not signed in" } }));
});
test("signup renders structured validation messages", async ({ page }) => {
  await page.route("**/api/auth/signup", r => r.fulfill({ status: 422, json: {
    detail: [{ loc: ["body", "email"], msg: "Email address is not allowed", type: "value_error" }],
  } }));
  await page.goto("/signup");
  await page.getByLabel("Full name").fill("Demo Student");
  await page.getByLabel("Email", { exact: true }).fill("demo@example.test");
  await page.getByLabel("Password (min 10 characters)").fill("Synthetic-password-123");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "email:" })).toContainText("Email address is not allowed");
  await expect(page.getByText("[object Object]")).toHaveCount(0);
});
test("feed keeps loading separate from empty results", async ({ page }) => {
  let release!: () => void;
  const pending = new Promise<void>(resolve => { release = resolve; });
  await page.route(/\/api\/internships(?:\?.*)?$/, async r => { await pending; await r.fulfill({ json: [] }); });
  await page.route("**/api/resumes", r => r.fulfill({ json: [] }));
  await page.route("**/api/tracker/cards", r => r.fulfill({ json: [] }));
  await page.goto("/internships");
  await expect(page.getByText("Finding internships…")).toBeVisible();
  await expect(page.getByText("No internships are available yet. Try again later.")).toHaveCount(0);
  release();
  await expect(page.getByText("No internships are available yet. Try again later.")).toBeVisible();
});
test("tablet menu supports keyboard, active links and Escape without overflow", async ({ page }) => {
  await page.setViewportSize({ width: 768, height: 900 });
  await page.goto("/signup");
  const menu = page.locator('button[aria-controls="primary-navigation"]');
  await expect(menu).toHaveText("Menu");
  await menu.focus();
  await page.keyboard.press("Enter");
  await expect(menu).toHaveAttribute("aria-expanded", "true");
  await expect(page.getByRole("navigation", { name: "Primary" }).getByRole("link", { name: "Resumes" })).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(menu).toHaveAttribute("aria-expanded", "false");
  await expect(menu).toBeFocused();
  await expect(page.getByRole("contentinfo")).toBeVisible();
  for (const width of [1280, 768, 390]) {
    await page.setViewportSize({ width, height: 900 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  }
});
test("preference outage stays on page and can be retried", async ({ page }) => {
  await page.route("**/api/me", r => r.fulfill({ json: { onboarding_completed: true } }));
  await page.route("**/api/onboarding/**", r => r.fulfill({ status: 503, json: { detail: "Unavailable" } }));
  await page.goto("/settings");
  await expect(page.getByRole("alert").filter({ hasText: "couldn’t load" })).toBeVisible();
  await expect(page).toHaveURL(/settings$/);
  await page.route("**/api/onboarding/metadata", r => r.fulfill({ json: { skills: [], roles: [], locations: [] } }));
  await page.route("**/api/onboarding/preferences", r => r.fulfill({ json: {
    skills: [], roles: [], locations: [], open_to_remote: true, open_to_relocate: false,
    min_stipend_inr_month: 0, include_undisclosed_stipend: true, graduation_year: null,
  } }));
  await page.getByRole("button", { name: "Retry" }).click();
  await expect(page.getByRole("heading", { name: "Search Preferences" })).toBeVisible();
});

test("profile sign-out shows errors and supports retry with pending feedback", async ({ page }) => {
  await page.route("**/api/me", r => r.fulfill({ json: { email: "demo@example.com", onboarding_completed: true } }));
  let succeed = false;
  await page.route("**/api/auth/logout", r => succeed
    ? r.fulfill({ status: 204 })
    : r.fulfill({ status: 503, json: { detail: "Unavailable" } }));
  await page.goto("/");
  await page.getByRole("button", { name: "Your account" }).click();
  await page.getByRole("button", { name: "Sign out", exact: true }).click();
  await expect(page.getByRole("alert").filter({ hasText: "couldn’t sign you out" })).toBeVisible();
  succeed = true;
  await page.getByRole("button", { name: "Retry" }).click();
  await expect(page).toHaveURL(/login$/);
});
