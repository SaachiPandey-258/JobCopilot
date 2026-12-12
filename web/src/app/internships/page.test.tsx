import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  ApiError,
  checkResume,
  createTrackerCardFromInternship,
  FitCheck,
  flagRequirement,
  Internship,
  listResumes,
  listInternships,
  listTrackerCards,
  TrackerCard,
  updateInternshipAction,
  writeShortNote,
} from "@/lib/api";
import InternshipsPage from "./page";
import JobBrowser from "@/components/JobBrowser";

vi.mock("@/lib/api", async importOriginal => ({
  ...(await importOriginal<typeof import("@/lib/api")>()),
  checkResume: vi.fn(),
  createTrackerCardFromInternship: vi.fn(),
  flagRequirement: vi.fn(),
  listResumes: vi.fn(),
  listInternships: vi.fn(),
  listTrackerCards: vi.fn(),
  updateInternshipAction: vi.fn(),
  writeShortNote: vi.fn(),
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
    vi.mocked(checkResume).mockReset();
    vi.mocked(flagRequirement).mockReset();
    vi.mocked(writeShortNote).mockReset();
    vi.mocked(createTrackerCardFromInternship).mockReset();
    vi.mocked(listResumes).mockResolvedValue([]);
    vi.mocked(listInternships).mockResolvedValue([posting]);
    vi.mocked(listTrackerCards).mockResolvedValue([]);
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
    fireEvent.click(await screen.findByRole("button", { name: "I applied" }));

    await waitFor(() => {
      expect(createTrackerCardFromInternship).toHaveBeenCalledWith(posting.id, "Applied");
    });
    expect(await screen.findByRole("button", { name: "In tracker: Applied" })).toBeDisabled();
  });

  const fit: FitCheck = {
    internship_id: "internship-1",
    resume: { id: "resume-1", label: "Backend resume" },
    resumes: [{ id: "resume-1", label: "Backend resume" }, { id: "resume-2", label: "General resume" }],
    chosen_automatically: true,
    score: 3.5,
    summary: "Your resume covers part of what this posting asks for.",
    breakdown: [{ label: "Required skills", detail: "1 of 2 covered" }],
    requirements: [
      { key: "k-python", label: "Python", tier: "required", status: "covered", support: "Built production APIs in Python." },
      { key: "k-go", label: "Go", tier: "required", status: "missing", support: null },
    ],
    flagged: [],
    suggestions: ["The posting asks for Go. If you have used it, add a bullet showing where. Add this only if you genuinely have it."],
    disclaimer: "This is an estimate from the wording of the posting and your resume. It is not an ATS score and not a prediction of the result.",
  };

  async function openCheck() {
    render(<InternshipsPage />);
    fireEvent.click(await screen.findByRole("button", { name: /Open Software Engineering Intern/ }));
    fireEvent.click(await screen.findByRole("button", { name: "Check my resume" }));
  }

  it("shows apply, save and applied actions in the detail panel", async () => {
    render(<InternshipsPage />);
    fireEvent.click(await screen.findByRole("button", { name: /Open Software Engineering Intern/ }));
    const dialog = await screen.findByRole("dialog");
    const apply = screen.getByRole("link", { name: "Apply on company site" });
    expect(apply).toHaveAttribute("href", posting.url);
    expect(apply).toHaveAttribute("target", "_blank");
    expect(apply).toHaveAttribute("rel", expect.stringContaining("noopener"));
    expect(screen.getByRole("button", { name: "I applied" })).toBeEnabled();
    expect(dialog).toHaveTextContent("Nothing is sent from here");
    fireEvent.click(within(dialog).getByRole("button", { name: "Save" }));
    await waitFor(() => expect(updateInternshipAction).toHaveBeenCalledWith("internship-1", { saved: true }));
    expect(within(dialog).queryByRole("button", { name: /Relevant|Hide/ })).not.toBeInTheDocument();
  });

  it("shows the fit score, the chosen resume, simple requirement rows and honest suggestions", async () => {
    vi.mocked(checkResume).mockResolvedValue(fit);
    await openCheck();

    expect(await screen.findByLabelText("Fit 3.5 out of 5")).toBeInTheDocument();
    expect(screen.getByText("Backend resume")).toBeInTheDocument();
    expect(screen.getByText("Required skills")).toBeInTheDocument();
    expect(screen.getByText("Covered")).toBeInTheDocument();
    expect(screen.getByText("Missing")).toBeInTheDocument();
    expect(screen.getByText(/Built production APIs in Python\./)).toBeInTheDocument();
    expect(screen.getByText(/Add this only if you genuinely have it/)).toBeInTheDocument();
    expect(screen.getByText(/not an ATS score/)).toBeInTheDocument();
    expect(checkResume).toHaveBeenCalledWith("internship-1", undefined);
    const text = screen.getByRole("dialog").textContent ?? "";
    for (const developerWord of ["hybrid", "extractive", "chunk", "citation", "greenhouse"]) {
      expect(text.toLowerCase()).not.toContain(developerWord);
    }
  });

  it("lets the user change the resume and recomputes with that choice", async () => {
    vi.mocked(checkResume).mockResolvedValue(fit);
    await openCheck();
    fireEvent.click(await screen.findByRole("button", { name: "change" }));
    vi.mocked(checkResume).mockResolvedValue({ ...fit, resume: { id: "resume-2", label: "General resume" }, score: 1, chosen_automatically: false });
    fireEvent.change(screen.getByRole("combobox", { name: "Resume to use" }), { target: { value: "resume-2" } });
    await waitFor(() => expect(checkResume).toHaveBeenLastCalledWith("internship-1", "resume-2"));
    expect(await screen.findByText("General resume")).toBeInTheDocument();
    expect(await screen.findByLabelText("Fit 1 out of 5")).toBeInTheDocument();
  });

  it("flags a requirement as wrong, shows the recomputed score and can restore it", async () => {
    vi.mocked(checkResume).mockResolvedValue(fit);
    vi.mocked(flagRequirement).mockResolvedValue({
      ...fit,
      score: 5,
      requirements: [fit.requirements[0]],
      flagged: [{ key: "k-go", label: "Go" }],
    });
    await openCheck();
    fireEvent.click(await screen.findByRole("button", { name: "Not a real requirement: Go" }));
    expect(await screen.findByLabelText("Fit 5 out of 5")).toBeInTheDocument();
    expect(flagRequirement).toHaveBeenCalledWith("internship-1", "k-go", true, undefined);
    expect(screen.getByText(/Removed from your score/)).toBeInTheDocument();
    vi.mocked(flagRequirement).mockResolvedValue(fit);
    fireEvent.click(screen.getByRole("button", { name: "Restore Go" }));
    expect(await screen.findByLabelText("Fit 3.5 out of 5")).toBeInTheDocument();
  });

  it("explains that a resume is needed instead of showing an error", async () => {
    vi.mocked(checkResume).mockRejectedValue(new ApiError(409, "Upload a resume to check how well it fits."));
    await openCheck();
    expect(await screen.findByText(/Upload a resume to see how well it fits/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Upload a resume" })).toHaveAttribute("href", "/resumes");
  });

  it("shows no score when the posting lists nothing to measure", async () => {
    vi.mocked(checkResume).mockResolvedValue({ ...fit, score: null, requirements: [], breakdown: [], suggestions: [], summary: "We could not find specific requirements in this posting, so there is nothing to score." });
    await openCheck();
    expect(await screen.findByText("Not enough detail to score")).toBeInTheDocument();
    expect(screen.queryByText(/out of 5/)).not.toBeInTheDocument();
  });

  it("writes an editable short note with one click, no approval, and copies it", async () => {
    vi.mocked(checkResume).mockResolvedValue(fit);
    vi.mocked(writeShortNote).mockResolvedValue({ note: "Hello,\n\n- Built production APIs in Python.", message: "AI writing is not available right now, so this note was put together from lines in your resume.", cache_hit: false });
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
    await openCheck();
    fireEvent.click(await screen.findByRole("button", { name: "Write a short note" }));
    const box = await screen.findByRole("textbox", { name: "Short note" });
    expect(box).toHaveValue("Hello,\n\n- Built production APIs in Python.");
    expect(screen.getByText(/AI writing is not available right now/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /review|approve|attach|save note/i })).not.toBeInTheDocument();
    fireEvent.change(box, { target: { value: "My edited note" } });
    fireEvent.click(screen.getByRole("button", { name: "Copy" }));
    await waitFor(() => expect(writeText).toHaveBeenCalledWith("My edited note"));
    expect(await screen.findByText("Copied")).toBeInTheDocument();
  });

  it("tells the user plainly when the note cannot be written", async () => {
    vi.mocked(checkResume).mockResolvedValue(fit);
    vi.mocked(writeShortNote).mockRejectedValue(new ApiError(429, "slow down", 20));
    await openCheck();
    fireEvent.click(await screen.findByRole("button", { name: "Write a short note" }));
    expect(await screen.findByText(/Try again in 20 seconds/)).toBeInTheDocument();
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
