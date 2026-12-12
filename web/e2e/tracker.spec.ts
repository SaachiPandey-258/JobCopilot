import { expect, test } from "@playwright/test";

const statuses = [
  "Saved",
  "Applied",
  "Online Assessment",
  "Interview",
  "Offer",
  "Rejected",
  "Withdrawn",
];

test("saves a feed posting, moves it, and keeps the move after refresh", async ({ page }) => {
  const cards: Record<string, unknown>[] = [];
  let saved = false;
  const now = "2026-12-13T00:00:00Z";
  const internship = {
    id: "post-1",
    source: "greenhouse",
    company: "Example Co",
    title: "Backend Intern",
    location: "Bengaluru",
    description: "Build APIs.",
    skills: ["Python"],
    requirements: [],
    stipend_inr_month: 20000,
    stipend_disclosed: true,
    remote: false,
    duration: "3 months",
    deadline: "2027-01-31",
    url: "https://example.test/jobs/1",
    published_at: null,
    is_internship: true,
    match_score: 80,
    skill_overlap: 1,
    embedding_similarity: 0.5,
    matched_skills: ["Python"],
    match_reasons: ["Matches Python."],
    saved,
    hidden: false,
    feedback: null,
    tracker_status: cards[0]?.status ?? null,
  };

  await page.route("**/api/internships**", async (route) => {
    if (route.request().method() === "GET") {
      await route.fulfill({ json: [{ ...internship, saved, tracker_status: cards[0]?.status ?? null }] });
      return;
    }
    const body = route.request().postDataJSON() as { saved?: boolean };
    saved = body.saved ?? false;
    if (saved && cards.length === 0) {
      cards.push({
        id: "card-1",
        internship_id: "post-1",
        title: "Backend Intern",
        company: "Example Co",
        location: "Bengaluru",
        deadline: "2027-01-31",
        url: "https://example.test/jobs/1",
        status: "Saved",
        position: 0,
        notes: null,
        resume_id: null,
        applied_at: null,
        next_step_at: null,
        created_at: now,
        updated_at: now,
        allowed_transitions: ["Applied", "Withdrawn"],
      });
    }
    await route.fulfill({
      json: { internship_id: "post-1", saved, hidden: false, feedback: null },
    });
  });

  await page.route("**/api/tracker/config", async (route) => {
    await route.fulfill({
      json: {
        statuses,
        transitions: {
          Saved: ["Applied", "Withdrawn"],
          Applied: ["Saved", "Online Assessment", "Interview", "Offer", "Rejected", "Withdrawn"],
          "Online Assessment": ["Applied", "Interview", "Offer", "Rejected", "Withdrawn"],
          Interview: ["Applied", "Online Assessment", "Offer", "Rejected", "Withdrawn"],
          Offer: ["Applied", "Interview", "Rejected", "Withdrawn"],
          Rejected: ["Saved", "Applied"],
          Withdrawn: ["Saved", "Applied"],
        },
      },
    });
  });
  await page.route("**/api/tracker/cards", async (route) => {
    await route.fulfill({ json: cards });
  });
  await page.route("**/api/tracker/cards/card-1", async (route) => {
    const body = route.request().postDataJSON() as {
      status?: string;
      position?: number;
    };
    Object.assign(cards[0], body, { updated_at: new Date().toISOString() });
    if (body.status === "Applied") {
      Object.assign(cards[0], {
        applied_at: "2026-12-13",
        allowed_transitions: [
          "Saved",
          "Online Assessment",
          "Interview",
          "Offer",
          "Rejected",
          "Withdrawn",
        ],
      });
    }
    await route.fulfill({ json: cards[0] });
  });
  await page.route("**/api/tracker/summary", async (route) => {
    const counts = Object.fromEntries(statuses.map((status) => [status, 0]));
    for (const card of cards) {
      const cardStatus = String(card.status);
      counts[cardStatus] = Number(counts[cardStatus]) + 1;
    }
    await route.fulfill({
      json: {
        counts,
        funnel: [
          { stage: "Tracked", count: cards.length },
          { stage: "Applied", count: cards.filter((card) => card.status !== "Saved").length },
          { stage: "Online Assessment", count: 0 },
          { stage: "Interview", count: 0 },
          { stage: "Offer", count: 0 },
        ],
      },
    });
  });
  await page.route("**/api/resumes", async (route) => {
    await route.fulfill({ json: [] });
  });

  await page.goto("/internships");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByRole("button", { name: "Unsave" })).toBeVisible();
  expect(cards).toHaveLength(1);

  await page.goto("/tracker");
  await expect(page.getByText("Backend Intern")).toBeVisible();
  await page.getByRole("button", { name: "Open Backend Intern at Example Co" }).click();
  await page.getByRole("dialog").getByLabel("Status").selectOption("Applied");
  await expect(page.getByLabel("Applied column").getByText("Backend Intern")).toBeVisible();
  await page.getByRole("button", { name: "Close" }).click();

  await page.reload();
  await expect(page.getByLabel("Applied column").getByText("Backend Intern")).toBeVisible();
  await expect(page.getByText("Apply by 2027-01-31")).toBeVisible();
});
