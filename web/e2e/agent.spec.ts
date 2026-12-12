import { expect, test } from "@playwright/test";

const now = "2026-12-13T00:00:00Z";
const claim = {
  requirement: "Python",
  text: "Built production APIs in Python.",
  source_chunk_ids: ["resume-chunk-1"],
};

test("a tracker card that already holds a fit note still renders it", async ({ page }) => {
  const posting = {
    id: "post-agent-1",
    company: "Example Co",
    title: "Backend Intern",
    location: "Bengaluru",
    url: "https://example.test/jobs/agent-1",
  };
  const card = {
    id: "agent-card-1",
    internship_id: posting.id,
    title: posting.title,
    company: posting.company,
    location: posting.location,
    deadline: null,
    url: posting.url,
    status: "Saved",
    position: 0,
    notes: null,
    resume_id: "resume-agent-1",
    applied_at: null,
    next_step_at: null,
    fit_note_claims: [{ ...claim, text: "production APIs in Python." }],
    resume_emphasis: [claim],
    draft_reviewed_at: now,
    created_at: now,
    updated_at: now,
    allowed_transitions: ["Applied", "Withdrawn"],
  };
  await page.route("**/api/me", (route) =>
    route.fulfill({ json: { name: "Demo", email: "demo@example.com", onboarding_completed: true } }),
  );
  await page.route("**/api/resumes", (route) => route.fulfill({ json: [] }));
  await page.route("**/api/tracker/cards", (route) => route.fulfill({ json: [card] }));
  await page.route("**/api/tracker/config", async (route) => {
    await route.fulfill({
      json: {
        statuses: ["Saved", "Applied", "Online Assessment", "Interview", "Offer", "Rejected", "Withdrawn"],
        transitions: {
          Saved: ["Applied", "Withdrawn"],
          Applied: [],
          "Online Assessment": [],
          Interview: [],
          Offer: [],
          Rejected: [],
          Withdrawn: [],
        },
      },
    });
  });
  await page.route("**/api/tracker/summary", (route) =>
    route.fulfill({ json: { counts: { Saved: 1, Applied: 0 }, funnel: [] } }),
  );

  await page.goto("/tracker");
  await page.getByRole("button", { name: "Open Backend Intern at Example Co" }).click();
  await expect(page.getByRole("region", { name: "Your note" })).toContainText("production APIs in Python.");
  await expect(page.getByText("resume-chunk-1")).toHaveCount(0);
  await expect(page.getByText(/reviewed/i)).toHaveCount(0);
});
