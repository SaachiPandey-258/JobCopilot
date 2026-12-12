import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { Internship, listInternships, updateInternshipAction } from "@/lib/api";
import InternshipsPage from "./page";

vi.mock("@/lib/api", () => ({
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
};

describe("InternshipsPage", () => {
  beforeEach(() => {
    vi.mocked(listInternships).mockResolvedValue([posting]);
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
});
