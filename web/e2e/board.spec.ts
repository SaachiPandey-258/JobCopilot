import { expect, test } from "@playwright/test";

const statuses = ["Saved", "Applied", "Online Assessment", "Interview", "Offer", "Rejected", "Withdrawn"];

test("all seven columns fit at 1280px, drawer opens, and there are no duplicate stats", async ({ page }) => {
  const now = "2026-12-13T00:00:00Z";
  const cards = statuses.map((status, index) => ({
    id: `c${index}`, internship_id: null, title: `Role ${index}`, company: "Example Co", location: "Pune",
    deadline: null, url: null, status, position: 0, notes: null, resume_id: null, applied_at: null,
    next_step_at: null, created_at: now, updated_at: now, allowed_transitions: ["Applied"],
  }));
  await page.route("**/api/me", r => r.fulfill({ json: { id: "u1", onboarding_completed: true } }));
  await page.route("**/api/tracker/config", r => r.fulfill({ json: { statuses, transitions: Object.fromEntries(statuses.map(s => [s, ["Applied"]])) } }));
  await page.route("**/api/tracker/cards", r => r.fulfill({ json: cards }));
  await page.route("**/api/resumes", r => r.fulfill({ json: [] }));

  await page.setViewportSize({ width: 1280, height: 900 });
  await page.goto("/tracker");
  for (const status of statuses) {
    const column = page.getByLabel(`${status} column`);
    await expect(column).toBeVisible();
    const box = await column.boundingBox();
    expect(box!.x + box!.width).toBeLessThanOrEqual(1280);
  }
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await expect(page.getByText("M6")).toHaveCount(0);
  await expect(page.getByText(/funnel/i)).toHaveCount(0);

  await page.getByRole("button", { name: "Open Role 0 at Example Co" }).click();
  await expect(page.getByRole("dialog", { name: "Role 0 details" })).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toHaveCount(0);

  for (const width of [768, 390]) {
    await page.setViewportSize({ width, height: 900 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  }
});
