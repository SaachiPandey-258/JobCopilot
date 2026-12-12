import { expect, test } from "@playwright/test";

const metadata = {
  skills: [
    { name: "JavaScript", aliases: ["js"] },
    { name: "Python", aliases: ["py"] },
  ],
  roles: ["Backend", "Full-Stack"],
  locations: ["Mumbai", "Bengaluru"],
};

test.describe("Onboarding wizard e2e", () => {
  test("redirects new user from /app to /onboarding and completes wizard", async ({ page }) => {
    let onboarded = false;
    let savedPrefs = {
      skills: [] as string[],
      roles: [] as string[],
      locations: [] as string[],
      open_to_remote: true,
      open_to_relocate: false,
      min_stipend_inr_month: 0,
      include_undisclosed_stipend: true,
      graduation_year: null as number | null,
      onboarding_completed: false,
    };

    await page.route("**/api/me", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          id: "u1",
          email: "saachi@example.com",
          name: "Saachi",
          has_password: true,
          has_google: false,
          onboarding_completed: onboarded,
          created_at: "2026-12-12T00:00:00Z",
        }),
      });
    });

    await page.route("**/api/onboarding/metadata", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(metadata),
      });
    });

    await page.route("**/api/onboarding/preferences", async (route) => {
      if (route.request().method() === "GET") {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify(savedPrefs),
        });
        return;
      }
      const body = route.request().postDataJSON();
      onboarded = true;
      savedPrefs = { ...body, onboarding_completed: true };
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(savedPrefs),
      });
    });

    await page.goto("/app");
    await expect(page).toHaveURL(/\/onboarding/);

    await page.getByLabel(/search skills/i).fill("js");
    await page.getByRole("button", { name: /\+ JavaScript/i }).click();
    await page.getByRole("button", { name: "Backend" }).click();
    await page.getByRole("button", { name: "Mumbai" }).click();
    await page.getByLabel(/minimum monthly stipend/i).fill("20000");
    await page.getByRole("button", { name: /save & continue/i }).click();

    await expect(page).toHaveURL(/\/app/);
    await expect(page.getByRole("heading", { name: "Find your next opportunity." })).toBeVisible();
    expect(savedPrefs.skills).toContain("JavaScript");
    expect(savedPrefs.roles).toContain("Backend");
    expect(savedPrefs.locations).toContain("Mumbai");
    expect(savedPrefs.min_stipend_inr_month).toBe(20000);
  });

  test("allows editing preferences later in /settings", async ({ page }) => {
    let savedPrefs = {
      skills: ["JavaScript"],
      roles: ["Backend"],
      locations: ["Mumbai"],
      open_to_remote: true,
      open_to_relocate: false,
      min_stipend_inr_month: 20000,
      include_undisclosed_stipend: true,
      graduation_year: 2027,
      onboarding_completed: true,
    };

    await page.route("**/api/me", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          id: "u1",
          email: "saachi@example.com",
          name: "Saachi",
          has_password: true,
          has_google: false,
          onboarding_completed: true,
          created_at: "2026-12-12T00:00:00Z",
        }),
      });
    });

    await page.route("**/api/onboarding/metadata", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(metadata),
      });
    });

    await page.route("**/api/onboarding/preferences", async (route) => {
      if (route.request().method() === "GET") {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify(savedPrefs),
        });
        return;
      }
      savedPrefs = { ...route.request().postDataJSON(), onboarding_completed: true };
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(savedPrefs),
      });
    });

    await page.goto("/settings");
    await page.getByRole("button", { name: "Full-Stack" }).click();
    await page.getByRole("button", { name: /save preferences/i }).click();
    await expect(page.getByRole("status")).toHaveText(/preferences saved/i);
  });
});
