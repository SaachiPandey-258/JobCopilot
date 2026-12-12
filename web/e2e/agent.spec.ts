import { expect, test } from "@playwright/test";

const now = "2026-12-13T00:00:00Z";
const claim = {
  requirement: "Python",
  text: "Built production APIs in Python.",
  source_chunk_ids: ["resume-chunk-1"],
};

test("reviews a grounded draft, attaches it, and renders it from the tracker", async ({ page }) => {
  const cards: Record<string, unknown>[] = [];
  const posting = {
    id: "post-agent-1",
    source: "greenhouse",
    company: "Example Co",
    title: "Backend Intern",
    location: "Bengaluru",
    description: "Build APIs.",
    skills: ["Python"],
    requirements: ["Python"],
    stipend_inr_month: null,
    stipend_disclosed: false,
    remote: false,
    duration: null,
    deadline: null,
    url: "https://example.test/jobs/agent-1",
    published_at: null,
    is_internship: true,
    match_score: 80,
    skill_overlap: 1,
    embedding_similarity: 0.5,
    matched_skills: ["Python"],
    match_reasons: ["Matches Python."],
    saved: false,
    hidden: false,
    feedback: null,
    tracker_status: null,
  };
  const makeCard = (attached = false) => ({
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
    resume_id: attached ? "resume-agent-1" : null,
    applied_at: null,
    next_step_at: null,
    fit_note_claims: attached ? [claim] : null,
    resume_emphasis: attached ? [claim] : null,
    draft_reviewed_at: attached ? now : null,
    created_at: now,
    updated_at: now,
    allowed_transitions: ["Applied", "Withdrawn"],
  });

  await page.route("**/api/internships**", async (route) => {
    await route.fulfill({ json: [posting] });
  });
  await page.route("**/api/resumes", async (route) => {
    await route.fulfill({
      json: [
        {
          id: "resume-agent-1",
          label: "Reviewed resume",
          parsed: { summary: "", education: [], skills: [], experience: [], projects: [], links: [] },
          status: "reviewed",
          parse_method: "rules",
          created_at: now,
          evidence_items: [],
        },
      ],
    });
  });
  await page.route("**/api/tracker/cards", async (route) => {
    await route.fulfill({ json: cards });
  });
  await page.route("**/api/agent/drafts/generate", async (route) => {
    await route.fulfill({
      json: {
        draft_id: "agent-draft-1",
        internship_id: posting.id,
        resume_id: "resume-agent-1",
        fit_claims: [claim],
        resume_emphasis: [claim],
        evidence: [],
        flagged_claims: [],
        covered_requirements: ["Python"],
        requirement_coverage: 1,
        used_fallback: true,
        fallback_reason: "LLM provider is disabled",
        cache_hit: false,
        steps: 0,
        estimated_tokens: 0,
      },
    });
  });
  await page.route("**/api/tracker/from-internship/post-agent-1", async (route) => {
    const card = makeCard();
    cards.push(card);
    await route.fulfill({ status: 201, json: card });
  });
  await page.route("**/api/agent/drafts/agent-draft-1/attach", async (route) => {
    const body = route.request().postDataJSON() as {
      fit_claims: typeof claim[];
      resume_emphasis: typeof claim[];
    };
    const card = {
      ...makeCard(true),
      fit_note_claims: body.fit_claims,
      resume_emphasis: body.resume_emphasis,
    };
    cards[0] = card;
    await route.fulfill({ json: card });
  });
  await page.route("**/api/tracker/config", async (route) => {
    await route.fulfill({
      json: {
        statuses: [
          "Saved",
          "Applied",
          "Online Assessment",
          "Interview",
          "Offer",
          "Rejected",
          "Withdrawn",
        ],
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
  await page.route("**/api/tracker/summary", async (route) => {
    await route.fulfill({
      json: {
        counts: { Saved: cards.length, Applied: 0 },
        funnel: [],
      },
    });
  });

  await page.goto("/internships");
  await page.getByRole("button", { name: /Open Backend Intern/ }).click();
  await page.getByLabel("Resume for Backend Intern draft").selectOption("resume-agent-1");
  await page.getByRole("button", { name: "Draft fit note" }).click();
  await expect(page.getByRole("textbox", { name: "Fit claim 1 for Backend Intern" })).toHaveValue(
    claim.text,
  );
  await page
    .getByRole("textbox", { name: "Fit claim 1 for Backend Intern" })
    .fill("production APIs in Python.");
  await page.getByRole("button", { name: "Save note to tracker" }).click();
  await expect(page.getByRole("status")).toHaveText(
    "Note saved to your tracker card.",
  );

  await page.goto("/tracker");
  await expect(page.getByRole("region", { name: "Reviewed fit note for Backend Intern" })).toContainText(
    "production APIs in Python.",
  );
  await expect(page.getByText("Source: resume-chunk-1").first()).toBeVisible();
});
