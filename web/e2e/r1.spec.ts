import { expect, test } from "@playwright/test";

const postings = Array.from({ length: 8 }, (_, index) => ({
  id: String(index), title: index === 0 ? "Product Intern" : "Engineering Intern " + index,
  company: "Example " + index, location: index === 0 ? "Mumbai" : "Bengaluru",
  description: "Work with the team.", skills: ["Python"], requirements: [], remote: index !== 0,
  stipend_disclosed: index !== 0, stipend_inr_month: index === 0 ? null : 20000,
  duration: "3 months", match_score: 90 - index, saved: index === 1, hidden: index === 7,
  matches_preferences: index === 0, url: "https://example.com", tracker_status: null,
  published_at: "2026-12-13", source: "lever", match_reasons: ["Internal ranking"],
}));
test.beforeEach(async ({ page }) => {
  await page.route("**/api/me", r => r.fulfill({ json: { name: "Demo", email: "demo@example.com", onboarding_completed: true } }));
  await page.route("**/api/internships**", r => r.fulfill({ json: postings }));
  await page.route("**/api/resumes", r => r.fulfill({ json: [] }));
  await page.route("**/api/tracker/cards", r => r.fulfill({ json: [] }));
});
test("home presents six matches and compact cards open a focused detail panel", async ({ page }) => {
  await page.goto("/app");
  await expect(page.getByRole("heading", { name: "Top matches for you" })).toBeVisible();
  await expect(page.getByRole("article")).toHaveCount(6);
  await expect(page.getByRole("link", { name: "Upload a resume" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Your applications" })).toBeVisible();
  await expect(page.getByText("lever", { exact: true })).toHaveCount(0);
  const open = page.getByRole("button", { name: "Open Product Intern at Example 0", exact: true });
  await open.focus();
  await page.keyboard.press("Enter");
  const dialog = page.getByRole("dialog");
  await expect(dialog).toContainText("Work with the team.");
  await expect(dialog.getByRole("button", { name: "Close details" })).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(dialog).toHaveCount(0);
  await expect(open).toBeFocused();
});
test("feed counts filters, explains unknown stipends and restores hidden results", async ({ page }) => {
  await page.goto("/internships");
  await expect(page.getByRole("heading", { name: "7 internships", exact: true })).toBeVisible();
  await page.getByRole("combobox", { name: "Stipend", exact: true }).selectOption("15000");
  await expect(page.getByRole("heading", { name: "6 internships", exact: true })).toBeVisible();
  await page.getByRole("combobox", { name: "Location", exact: true }).selectOption("Mumbai");
  await expect(page.getByText(/Stipend excludes|Location excludes/)).toBeVisible();
  await page.getByRole("button", { name: "Relax filters" }).click();
  await page.getByRole("button", { name: "Only show preferred matches" }).click();
  await expect(page.getByRole("heading", { name: "1 internship", exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Show them", exact: true }).click();
  await page.getByRole("button", { name: "Show hidden", exact: true }).click();
  await expect(page.getByRole("heading", { name: "8 internships", exact: true })).toBeVisible();
  await page.getByRole("searchbox").fill("Product");
  await expect(page.getByRole("heading", { name: "1 internship", exact: true })).toBeVisible();
});
test("header geometry is shared and filter controls align without overflow", async ({ page }) => {
  for (const width of [1280, 768, 390]) {
    await page.setViewportSize({ width, height: 900 });
    const headers = [];
    for (const path of ["/app", "/internships", "/signup"]) {
      await page.goto(path);
      const header = await page.getByRole("banner").boundingBox();
      headers.push(header?.height);
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    }
    expect(new Set(headers).size).toBe(1);
  }
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.goto("/internships");
  const controls = await page.locator(".filter-row select").evaluateAll(els => els.map(el => ({ y: el.getBoundingClientRect().top, h: el.getBoundingClientRect().height })));
  expect(new Set(controls.map(c => c.y)).size).toBe(1);
  expect(new Set(controls.map(c => c.h)).size).toBe(1);
});
