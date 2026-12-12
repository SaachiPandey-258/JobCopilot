import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  createTrackerCardFromInternship,
  EvidenceResponse,
  getInternshipEvidence,
  Internship,
  listInternships,
  TrackerCard,
  updateInternshipAction,
} from "@/lib/api";
import InternshipsPage from "./page";

vi.mock("@/lib/api", () => ({
  createTrackerCardFromInternship: vi.fn(),
  getInternshipEvidence: vi.fn(),
  listInternships: vi.fn(),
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
  beforeEach(() => {
    vi.mocked(createTrackerCardFromInternship).mockReset();
    vi.mocked(getInternshipEvidence).mockReset();
    vi.mocked(listInternships).mockResolvedValue([posting]);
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

  it("shows match reasons and sends save actions", async () => {
    render(<InternshipsPage />);

    expect(await screen.findByText("Match score: 88%")).toBeInTheDocument();
    expect(screen.getByText("Matches Python.")).toBeInTheDocument();
    expect(screen.getByText("Location matches Bengaluru.")).toBeInTheDocument();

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
      created_at: "2026-12-13T00:00:00Z",
      updated_at: "2026-12-13T00:00:00Z",
      allowed_transitions: ["Saved", "Online Assessment"],
    };
    vi.mocked(listInternships).mockResolvedValue([{ ...posting, tracker_status: "Saved" }]);
    vi.mocked(createTrackerCardFromInternship).mockResolvedValue(appliedCard);
    render(<InternshipsPage />);

    fireEvent.click(await screen.findByRole("button", { name: "Mark applied" }));

    await waitFor(() => {
      expect(createTrackerCardFromInternship).toHaveBeenCalledWith(posting.id, "Applied");
    });
    expect(await screen.findByRole("button", { name: "In tracker: Applied" })).toBeDisabled();
  });

  it("shows extractive resume evidence with source chunk citations", async () => {
    render(<InternshipsPage />);

    fireEvent.click(await screen.findByRole("button", { name: "Show resume evidence" }));

    expect(await screen.findByText("Requirement: Python service development")).toBeInTheDocument();
    expect(screen.getByText("Built production APIs in Python.")).toBeInTheDocument();
    expect(screen.getByText(/Citation resume-chunk-1/)).toBeInTheDocument();
    expect(getInternshipEvidence).toHaveBeenCalledWith("internship-1", "hybrid");
  });
});
