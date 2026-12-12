import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  createTrackerCard,
  getTrackerConfig,
  getTrackerSummary,
  listResumes,
  listTrackerCards,
  TrackerCard,
  TrackerConfig,
  TrackerStatus,
  TrackerSummary,
  updateTrackerCard,
} from "@/lib/api";
import TrackerPage from "./page";

vi.mock("@/lib/api", () => ({
  createTrackerCard: vi.fn(),
  getTrackerConfig: vi.fn(),
  getTrackerSummary: vi.fn(),
  listResumes: vi.fn(),
  listTrackerCards: vi.fn(),
  updateTrackerCard: vi.fn(),
}));

const statuses: TrackerStatus[] = [
  "Saved",
  "Applied",
  "Online Assessment",
  "Interview",
  "Offer",
  "Rejected",
  "Withdrawn",
];
const config: TrackerConfig = {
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
};
const card: TrackerCard = {
  id: "card-1",
  internship_id: "post-1",
  title: "Backend Intern",
  company: "Example Co",
  location: "Bengaluru",
  deadline: "2027-01-31",
  url: "https://example.test/jobs/1",
  status: "Saved",
  position: 0,
  notes: "<script>unsafe()</script>",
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
const summary: TrackerSummary = {
  counts: {
    Saved: 1,
    Applied: 0,
    "Online Assessment": 0,
    Interview: 0,
    Offer: 0,
    Rejected: 0,
    Withdrawn: 0,
  },
  funnel: [{ stage: "Tracked", count: 1 }],
};

describe("TrackerPage", () => {
  beforeEach(() => {
    vi.mocked(getTrackerConfig).mockResolvedValue(config);
    vi.mocked(listTrackerCards).mockResolvedValue([card]);
    vi.mocked(listResumes).mockResolvedValue([]);
    vi.mocked(getTrackerSummary).mockResolvedValue(summary);
    vi.mocked(createTrackerCard).mockReset();
    vi.mocked(updateTrackerCard).mockReset();
  });

  it("renders card notes as text and moves with the accessible menu", async () => {
    const updatedCard: TrackerCard = {
      ...card,
      status: "Applied",
      applied_at: "2026-12-13",
      updated_at: "2026-12-13T00:01:00Z",
      allowed_transitions: config.transitions.Applied,
    };
    vi.mocked(updateTrackerCard).mockResolvedValue(updatedCard);

    const { container } = render(<TrackerPage />);
    const title = await screen.findByText("Backend Intern");
    const cardElement = title.closest("article");
    expect(cardElement).not.toBeNull();
    expect(within(cardElement as HTMLElement).getByRole("textbox")).toHaveValue(
      "<script>unsafe()</script>",
    );
    expect(cardElement?.querySelector("script")).toBeNull();
    expect(within(cardElement as HTMLElement).getByText("Deadline: 2027-01-31")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Move to status for Backend Intern"), {
      target: { value: "Applied" },
    });
    await waitFor(() => {
      expect(updateTrackerCard).toHaveBeenCalledWith("card-1", { status: "Applied" });
    });
    await waitFor(() => {
      expect(container.querySelector('[aria-label="Applied column"]')).toHaveTextContent(
        "Backend Intern",
      );
    });
  });

  it("rolls an optimistic move back and reports a failed save", async () => {
    vi.mocked(updateTrackerCard).mockRejectedValue(new Error("Connection failed"));
    const { container } = render(<TrackerPage />);

    const menu = await screen.findByLabelText("Move to status for Backend Intern");
    fireEvent.change(menu, { target: { value: "Applied" } });

    expect(await screen.findByRole("alert")).toHaveTextContent("Connection failed");
    expect(container.querySelector('[aria-label="Saved column"]')).toHaveTextContent(
      "Backend Intern",
    );
    expect(container.querySelector('[aria-label="Applied column"]')).not.toHaveTextContent(
      "Backend Intern",
    );
  });
});
