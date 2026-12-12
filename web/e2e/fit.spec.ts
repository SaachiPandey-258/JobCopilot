import { expect, test } from "@playwright/test";

const posting = {
  id: "fit-1", source: "greenhouse", company: "Example Co", title: "Backend Intern",
  location: "Bengaluru", description: "Build APIs with Python. Go is a plus.", skills: ["Python", "Go"],
  requirements: [], stipend_inr_month: 25000, stipend_disclosed: true, remote: false, duration: "3 months",
  deadline: null, url: "https://example.test/jobs/fit-1", published_at: null, is_internship: true,
  match_score: 80, skill_overlap: 1, embedding_similarity: 0.5, matched_skills: ["Python"],
  match_reasons: ["Matches Python."], saved: false, hidden: false, feedback: null, tracker_status: null,
};
const resumes = [{ id: "r1", label: "Backend resume" }, { id: "r2", label: "General resume" }];
const disclaimer =
  "This is an estimate from the wording of the posting and your resume. It is not an ATS score and not a prediction of the result.";
const python = { key: "k-py", label: "Python", tier: "required", status: "covered", support: "Built REST APIs in Python serving 50k requests a day." };
const go = { key: "k-go", label: "Go", tier: "preferred", status: "missing", support: null };

function check(resume: { id: string; label: string }, flagged: boolean) {
  return {
    internship_id: "fit-1", resume, resumes, chosen_automatically: resume.id === "r1",
    score: resume.id === "r2" ? 1 : flagged ? 5 : 3.5,
    summary: "Your resume covers part of what this posting asks for.",
    breakdown: [{ label: "Required skills", detail: "1 of 1 covered" }],
    requirements: flagged ? [python] : [python, go],
    flagged: flagged ? [{ key: "k-go", label: "Go" }] : [],
    suggestions: flagged ? [] : ["Go is a nice-to-have here. Add this only if you genuinely have it."],
    disclaimer,
  };
}

test("check my resume, change resume, flag a requirement, write and copy a note", async ({ page, context }) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  let applied = false;
  const calls: string[] = [];
  await page.route("**/api/me", r => r.fulfill({ json: { name: "Demo", email: "demo@example.com", onboarding_completed: true } }));
  await page.route("**/api/internships**", r => r.fulfill({ json: [{ ...posting, tracker_status: applied ? "Applied" : null }] }));
  await page.route("**/api/resumes", r => r.fulfill({ json: [] }));
  await page.route("**/api/tracker/cards", r => r.fulfill({ json: [] }));
  await page.route("**/api/tracker/from-internship/fit-1", r => { applied = true; return r.fulfill({ status: 201, json: { status: "Applied" } }); });
  await page.route("**/api/fit/check", r => {
    const body = r.request().postDataJSON() as { resume_id?: string };
    calls.push(`check:${body.resume_id ?? "auto"}`);
    return r.fulfill({ json: check(body.resume_id === "r2" ? resumes[1] : resumes[0], false) });
  });
  await page.route("**/api/fit/feedback", r => {
    const body = r.request().postDataJSON() as { requirement_key: string; wrong: boolean };
    calls.push(`feedback:${body.requirement_key}:${body.wrong}`);
    return r.fulfill({ json: check(resumes[0], body.wrong) });
  });
  await page.route("**/api/fit/note", r => r.fulfill({ json: {
    note: "Hello,\n\nI am applying for the Backend Intern internship at Example Co.\n\n- Built REST APIs in Python serving 50k requests a day.\n\nDemo",
    message: "AI writing is not available right now, so this note was put together from lines in your resume.",
    cache_hit: false,
  } }));

  await page.goto("/internships");
  await page.getByRole("button", { name: /Open Backend Intern/ }).click();
  const dialog = page.getByRole("dialog");
  const apply = dialog.getByRole("link", { name: "Apply on company site" });
  await expect(apply).toHaveAttribute("href", posting.url);
  await expect(apply).toHaveAttribute("target", "_blank");

  await dialog.getByRole("button", { name: "Check my resume" }).click();
  await expect(dialog.getByLabel("Fit 3.5 out of 5")).toBeVisible();
  await expect(dialog.getByText("Backend resume")).toBeVisible();
  await expect(dialog.getByText(/Built REST APIs in Python/)).toBeVisible();
  await expect(dialog.getByText(/not an ATS score/)).toBeVisible();
  await expect(dialog.getByText(/Add this only if you genuinely have it/)).toBeVisible();

  await dialog.getByRole("button", { name: "change" }).click();
  await dialog.getByRole("combobox", { name: "Resume to use" }).selectOption("r2");
  await expect(dialog.getByLabel("Fit 1 out of 5")).toBeVisible();
  await dialog.getByRole("button", { name: "change" }).click();
  await dialog.getByRole("combobox", { name: "Resume to use" }).selectOption("");
  await expect(dialog.getByLabel("Fit 3.5 out of 5")).toBeVisible();

  await dialog.getByRole("button", { name: "Not a real requirement: Go" }).click();
  await expect(dialog.getByLabel("Fit 5 out of 5")).toBeVisible();
  await expect(dialog.getByText(/Removed from your score/)).toBeVisible();

  await dialog.getByRole("button", { name: "Write a short note" }).click();
  const note = dialog.getByRole("textbox", { name: "Short note" });
  await expect(note).toContainText("Built REST APIs in Python");
  await expect(dialog.getByRole("button", { name: /approve|review|attach/i })).toHaveCount(0);
  await note.fill("My edited note");
  await dialog.getByRole("button", { name: "Copy" }).click();
  await expect(dialog.getByText("Copied")).toBeVisible();
  expect(await page.evaluate(() => navigator.clipboard.readText())).toBe("My edited note");

  await dialog.getByRole("button", { name: "I applied" }).click();
  await expect(dialog.getByRole("button", { name: "In tracker: Applied" })).toBeDisabled();
  expect(calls).toEqual(["check:auto", "check:r2", "check:auto", "feedback:k-go:true"]);

  // 390px only has to not break: nothing may scroll sideways, in the page or in the panel.
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  expect(await dialog.evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true);
});
