import { expect, test } from "@playwright/test";

const entries = [
  { kind: "experience", title: "Backend Intern, Acme", dates: "May 2026 - Jul 2026", bullets: ["Built REST APIs.", "Added CI."] },
  { kind: "experience", title: "Data Intern, Beta", dates: "2025", bullets: ["Cleaned data."] },
  { kind: "project", title: "URL Shortener", dates: "", bullets: ["Used Redis."] },
  { kind: "education", title: "B.Tech Computer Engineering", dates: "2023 - 2027", bullets: [] },
];
const make = (id: string, label: string, isDefault: boolean, skills = ["Python", "FastAPI"]) => ({
  id, label, status: "ready", is_default: isDefault, parse_method: "rules", created_at: "2026-12-12T00:00:00Z",
  evidence_items: [],
  parsed: { summary: "", education: [], experience: [], projects: [], links: [], skills, entries },
});

test("upload is usable at once: chips, one card per entry, default choice, no review or role mapping", async ({ page }) => {
  let resumes = [make("r1", "Backend Resume", true)];
  await page.route("**/api/me", r => r.fulfill({ json: { id: "u1", onboarding_completed: true } }));
  await page.route("**/api/resumes", r => r.fulfill({ json: resumes }));
  await page.route("**/api/resumes/upload", r => {
    const created = make("r2", "Product Resume", false, ["Figma"]);
    resumes = [created, ...resumes];
    return r.fulfill({ status: 201, json: created });
  });
  await page.route("**/api/resumes/r2/default", r => {
    resumes = resumes.map(x => ({ ...x, is_default: x.id === "r2" }));
    return r.fulfill({ json: resumes[0] });
  });
  await page.route("**/api/resumes/r1", async r => {
    const body = r.request().postDataJSON();
    resumes = resumes.map(x => (x.id === "r1" ? { ...x, parsed: body.parsed } : x));
    await r.fulfill({ json: resumes.find(x => x.id === "r1") });
  });

  for (const width of [1280, 768, 390]) {
    await page.setViewportSize({ width, height: 900 });
    await page.goto("/resumes");
    await expect(page.getByRole("heading", { name: "Resumes", exact: true })).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  }
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.goto("/resumes");
  await expect(page.getByRole("article")).toHaveCount(4);
  await expect(page.getByText("Backend Intern, Acme")).toBeVisible();
  for (const banned of [/review/i, /mapping/i, /pending/i]) {
    await expect(page.locator("main").getByText(banned)).toHaveCount(0);
  }

  await page.getByRole("button", { name: "Remove Python" }).click();
  await expect(page.getByText("Saved.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Remove Python" })).toHaveCount(0);

  await page.getByLabel("Resume file (PDF or DOCX)").setInputFiles({ name: "p.docx", mimeType: "application/octet-stream", buffer: Buffer.from("x") });
  await page.getByRole("button", { name: "Upload" }).click();
  await expect(page.getByRole("heading", { name: "Product Resume" })).toBeVisible();
  await page.getByRole("button", { name: "Make default" }).click();
  await expect(page.getByText("Default resume")).toBeVisible();
});
