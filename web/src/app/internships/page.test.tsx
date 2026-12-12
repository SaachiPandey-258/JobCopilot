import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  AgentDraft,
  attachAgentDraft,
  createTrackerCardFromInternship,
  EvidenceResponse,
  generateAgentDraft,
  getInternshipEvidence,
  Internship,
  listResumes,
  listInternships,
  listTrackerCards,
  TrackerCard,
  updateInternshipAction,
} from "@/lib/api";
import InternshipsPage from "./page";
import JobBrowser from "@/components/JobBrowser";

vi.mock("@/lib/api", () => ({
  attachAgentDraft: vi.fn(),
  createTrackerCardFromInternship: vi.fn(),
  generateAgentDraft: vi.fn(),
  getInternshipEvidence: vi.fn(),
  listResumes: vi.fn(),
  listInternships: vi.fn(),
  listTrackerCards: vi.fn(),
  updateInternshipAction: vi.fn(),
}));

const posting: Internship = {
  id: "internship-1",
  source: "greenhouse",
  company: "Example",
  title: "Software Engineering Intern",
  location: "Bengaluru",
  description: "Build APIs.",
  skills: ["Python"],
  requirements: [],
  stipend_inr_month: 25000,
  stipend_disclosed: true,
  remote: false,
  duration: "3 months",
  deadline: null,
  url: "https://example.test/jobs/1",
  published_at: null,
  is_internship: true,
  match_score: 87.5,
  skill_overlap: 1,
  embedding_similarity: 0.75,
  matched_skills: ["Python"],
  match_reasons: ["Matches Python.", "Location matches Bengaluru."],
  saved: false,
  hidden: false,
  feedback: null,
  tracker_status: null,
};

describe("InternshipsPage", () => {
  it("shows loading until an empty feed has actually arrived", async () => {
    let resolve!: (items: Internship[]) => void;
    vi.mocked(listInternships).mockReturnValueOnce(new Promise(done => { resolve = done; }));
    render(<InternshipsPage />);
    expect(screen.getByText("Finding internships…")).toBeInTheDocument();
    expect(screen.queryByText("No internships match these filters yet.")).not.toBeInTheDocument();
    resolve([]);
    await screen.findByText("No internships are available yet. Try again later.");
    expect(screen.queryByText("Finding internships…")).not.toBeInTheDocument();
  });

  beforeEach(() => {
    vi.mocked(attachAgentDraft).mockReset();
    vi.mocked(createTrackerCardFromInternship).mockReset();
    vi.mocked(generateAgentDraft).mockReset();
    vi.mocked(getInternshipEvidence).mockReset();
    vi.mocked(listResumes).mockResolvedValue([]);
    vi.mocked(listInternships).mockResolvedValue([posting]);
    vi.mocked(listTrackerCards).mockResolvedValue([]);
    vi.mocked(getInternshipEvidence).mockResolvedValue({
      internship_id: posting.id,
      resume_id: "resume-1",
      strategy: "hybrid",
      requirements: [
        {
          requirement: "Python service development",
          posting_source_chunk_id: "posting-chunk-1",
          evidence: [
            {
              source_chunk_id: "resume-chunk-1",
              evidence_item_id: "evidence-1",
              source: "Backend resume",
              section_label: "Project: API",
              text: "Built production APIs in Python.",
              score: 0.87,
            },
          ],
        },
      ],
    } satisfies EvidenceResponse);
    vi.mocked(updateInternshipAction).mockResolvedValue({
      saved: true,
      hidden: false,
      feedback: null,
    });
  });

  it("shows compact matching information and sends save actions", async () => {
    render(<InternshipsPage />);

    expect(await screen.findByText("88% match")).toBeInTheDocument();
    expect(screen.queryByText("Matches Python.")).not.toBeInTheDocument();
    expect(screen.queryByText("Location matches Bengaluru.")).not.toBeInTheDocument();
    expect(screen.getByText("₹25,000/month · 3 months")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(updateInternshipAction).toHaveBeenCalledWith("internship-1", { saved: true });
    });
  });

  it("allows marking a saved feed posting as applied", async () => {
    const appliedCard: TrackerCard = {
      id: "card-1",
      internship_id: posting.id,
      title: posting.title,
      company: posting.company,
      location: posting.location,
      deadline: posting.deadline,
      url: posting.url,
      status: "Applied",
      position: 0,
      notes: null,
      resume_id: null,
      applied_at: "2026-12-13",
      next_step_at: null,
      fit_note_claims: null,
      resume_emphasis: null,
      draft_reviewed_at: null,
      created_at: "2026-12-13T00:00:00Z",
      updated_at: "2026-12-13T00:00:00Z",
      allowed_transitions: ["Saved", "Online Assessment"],
    };
    vi.mocked(listInternships).mockResolvedValue([{ ...posting, tracker_status: "Saved" }]);
    vi.mocked(createTrackerCardFromInternship).mockResolvedValue(appliedCard);
    render(<InternshipsPage />);

    fireEvent.click(await screen.findByRole("button", { name: /Open Software Engineering Intern/ }));
    fireEvent.click(await screen.findByRole("button", { name: "I applied externally" }));

    await waitFor(() => {
      expect(createTrackerCardFromInternship).toHaveBeenCalledWith(posting.id, "Applied");
    });
    expect(await screen.findByRole("button", { name: "In tracker: Applied" })).toBeDisabled();
  });

  it("shows supporting resume evidence without internal citations", async () => {
    render(<InternshipsPage />);

    fireEvent.click(await screen.findByRole("button", { name: /Open Software Engineering Intern/ }));
    fireEvent.click(await screen.findByRole("button", { name: "Check my resume" }));

    expect(await screen.findByText("Requirement: Python service development")).toBeInTheDocument();
    expect(screen.getByText("Built production APIs in Python.")).toBeInTheDocument();
    expect(screen.queryByText(/Citation resume-chunk-1/)).not.toBeInTheDocument();
    expect(getInternshipEvidence).toHaveBeenCalledWith("internship-1", "hybrid");
  });

  it("generates an editable draft and attaches only after explicit review", async () => {
    const claim = {
      requirement: "Python",
      text: "Built production APIs in Python.",
      source_chunk_ids: ["resume-chunk-1"],
    };
    const savedCard: TrackerCard = {
      id: "card-draft",
      internship_id: posting.id,
      title: posting.title,
      company: posting.company,
      location: posting.location,
      deadline: posting.deadline,
      url: posting.url,
      status: "Saved",
      position: 0,
      notes: null,
      resume_id: null,
      applied_at: null,
      next_step_at: null,
      fit_note_claims: null,
      resume_emphasis: null,
      draft_reviewed_at: null,
      created_at: "2026-12-13T00:00:00Z",
      updated_at: "2026-12-13T00:00:00Z",
      allowed_transitions: ["Applied", "Withdrawn"],
    };
    const draft: AgentDraft = {
      draft_id: "draft-1",
      internship_id: posting.id,
      resume_id: "resume-1",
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
    };
    vi.mocked(listResumes).mockResolvedValue([
      {
        id: "resume-1",
        label: "Reviewed resume",
        parsed: { summary: "", education: [], skills: [], experience: [], projects: [], links: [] },
        status: "reviewed",
        parse_method: "rules",
        created_at: "2026-12-13T00:00:00Z",
        evidence_items: [],
      },
    ]);
    vi.mocked(generateAgentDraft).mockResolvedValue(draft);
    vi.mocked(createTrackerCardFromInternship).mockResolvedValue(savedCard);
    vi.mocked(attachAgentDraft).mockResolvedValue({
      ...savedCard,
      fit_note_claims: [claim],
      resume_emphasis: [claim],
      draft_reviewed_at: "2026-12-13T00:00:00Z",
    });

    render(<InternshipsPage />);
    fireEvent.click(await screen.findByRole("button", { name: /Open Software Engineering Intern/ }));
    fireEvent.change(
      await screen.findByRole("combobox", { name: "Resume for Software Engineering Intern draft" }),
      { target: { value: "resume-1" } },
    );
    fireEvent.click(screen.getByRole("button", { name: "Draft fit note" }));

    const fitClaim = await screen.findByRole("textbox", {
      name: "Fit claim 1 for Software Engineering Intern",
    });
    expect(fitClaim).toHaveValue(claim.text);
    expect(attachAgentDraft).not.toHaveBeenCalled();

    fireEvent.change(fitClaim, { target: { value: "production APIs in Python." } });
    fireEvent.click(
      screen.getByRole("button", { name: "Save note to tracker" }),
    );

    await waitFor(() => {
      expect(attachAgentDraft).toHaveBeenCalledWith("draft-1", {
        tracker_card_id: "card-draft",
        reviewed: true,
        fit_claims: [{ ...claim, text: "production APIs in Python." }],
        resume_emphasis: [claim],
      });
    });
    expect(await screen.findByRole("status")).toHaveTextContent(
      "Note saved to your tracker card.",
    );
  });
  it("filters search, role, location, stipend, remote and saved, then restores results", async () => {
    vi.mocked(listInternships).mockResolvedValue([
      { ...posting, saved: true, remote: true },
      { ...posting, id: "other", title: "Product Intern", location: "Mumbai", company: "Second", stipend_inr_month: null, stipend_disclosed: false },
    ]);
    render(<InternshipsPage />);
    await screen.findByText("2 internships");
    fireEvent.change(screen.getByRole("searchbox"), { target: { value: "Second" } });
    expect(screen.getByText("1 internship")).toBeInTheDocument();
    fireEvent.click(screen.getByText("Clear filters"));
    for (const [label, value] of [["Role", "Software Engineering Intern"], ["Location", "Bengaluru"], ["Stipend", "15000"], ["Work mode", "remote"], ["Saved only", "saved"]]) {
      fireEvent.change(screen.getByRole("combobox", { name: label }), { target: { value } });
      expect(screen.getByText("1 internship")).toBeInTheDocument();
      fireEvent.click(screen.getByText("Clear filters"));
    }
    fireEvent.change(screen.getByRole("searchbox"), { target: { value: "absent" } });
    expect(screen.getByText(/Search excludes 2 of 2/)).toBeInTheDocument();
    fireEvent.click(screen.getByText("Relax filters"));
    expect(screen.getByText("2 internships")).toBeInTheDocument();
  });

  it("explains hidden and preference exclusions and can show both", async () => {
    vi.mocked(listInternships).mockResolvedValue([
      { ...posting, matches_preferences: false },
      { ...posting, id: "hidden", title: "Hidden role", hidden: true },
    ]);
    render(<InternshipsPage />);
    await screen.findByText("1 internship");
    fireEvent.click(screen.getByText("Only show preferred matches"));
    expect(screen.getByText(/Preferences excludes 1 of 1/)).toBeInTheDocument();
    fireEvent.click(screen.getByText("Show them"));
    expect(screen.getByText("1 internship")).toBeInTheDocument();
    fireEvent.click(screen.getByText("Show hidden"));
    expect(screen.getByText("2 internships")).toBeInTheDocument();
  });

  it("limits home matches to six and offers a resume upload and application summary", async () => {
    vi.mocked(listInternships).mockResolvedValue(Array.from({ length: 8 }, (_, i) => ({ ...posting, id: String(i) })));
    render(<JobBrowser home />);
    await screen.findByText("Top matches for you");
    expect(screen.getAllByRole("article")).toHaveLength(6);
    expect(await screen.findByText("Upload a resume")).toHaveAttribute("href", "/resumes");
    expect(screen.getByText("Your applications")).toBeInTheDocument();
    expect(screen.getByText("View tracker →")).toHaveAttribute("href", "/tracker");
    expect(screen.queryByRole("combobox")).not.toBeInTheDocument();
  });

  it("sorts by date and stipend and opens details by keyboard without displaying internals", async () => {
    vi.mocked(listInternships).mockResolvedValue([
      posting,
      { ...posting, id: "new", title: "New role", match_score: 1, stipend_inr_month: 90000, published_at: "2026-12-13" },
    ]);
    render(<InternshipsPage />);
    await screen.findByText("2 internships");
    fireEvent.change(screen.getByRole("combobox", { name: "Sort" }), { target: { value: "stipend" } });
    expect(screen.getAllByRole("article")[0]).toHaveTextContent("New role");
    fireEvent.change(screen.getByRole("combobox", { name: "Sort" }), { target: { value: "newest" } });
    expect(screen.getAllByRole("article")[0]).toHaveTextContent("New role");
    fireEvent.click(screen.getByRole("button", { name: /Open New role/ }));
    expect(screen.getByRole("dialog")).toHaveTextContent("Build APIs.");
    expect(screen.queryByText("greenhouse")).not.toBeInTheDocument();
    fireEvent.keyDown(screen.getByRole("dialog"), { key: "Escape" });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

});
