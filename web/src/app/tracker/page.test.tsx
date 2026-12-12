import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  createTrackerCard,
  getTrackerConfig,
  listResumes,
  listTrackerCards,
  TrackerCard,
  TrackerConfig,
  TrackerStatus,
  updateTrackerCard,
} from "@/lib/api";
import TrackerPage from "./page";

vi.mock("@/lib/api", () => ({
  createTrackerCard: vi.fn(),
  getTrackerConfig: vi.fn(),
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
function openCard() {
  fireEvent.click(screen.getByRole("button", { name: "Open Backend Intern at Example Co" }));
}

describe("TrackerPage", () => {
  beforeEach(() => {
    vi.mocked(getTrackerConfig).mockResolvedValue(config);
    vi.mocked(listTrackerCards).mockResolvedValue([card]);
    vi.mocked(listResumes).mockResolvedValue([]);
    vi.mocked(createTrackerCard).mockReset();
    vi.mocked(updateTrackerCard).mockReset();
  });

  it("shows compact cards with no duplicate stats, funnel or milestone label", async () => {
    const { container } = render(<TrackerPage />);
    const title = await screen.findByText("Backend Intern");
    const cardElement = title.closest("article") as HTMLElement;
    expect(within(cardElement).getByText("Apply by 2027-01-31")).toBeInTheDocument();
    expect(within(cardElement).queryByRole("textbox")).toBeNull();
    expect(screen.queryByText(/funnel/i)).toBeNull();
    expect(screen.queryByText(/M6/)).toBeNull();
    expect(screen.queryByRole("region", { name: "Application summary" })).toBeNull();
    expect(container.querySelectorAll("[aria-label$=' column']")).toHaveLength(7);
  });

  it("opens a side drawer, renders notes as text and moves with the status select", async () => {
    const updatedCard: TrackerCard = {
      ...card,
      status: "Applied",
      applied_at: "2026-12-13",
      updated_at: "2026-12-13T00:01:00Z",
      allowed_transitions: config.transitions.Applied,
    };
    vi.mocked(updateTrackerCard).mockResolvedValue(updatedCard);

    const { container } = render(<TrackerPage />);
    await screen.findByText("Backend Intern");
    openCard();
    const drawer = screen.getByRole("dialog", { name: "Backend Intern details" });
    expect(within(drawer).getByLabelText("Notes")).toHaveValue("<script>unsafe()</script>");
    expect(drawer.querySelector("script")).toBeNull();
    expect(within(drawer).getByRole("link", { name: "Open posting" })).toHaveAttribute("rel", "noopener noreferrer");

    fireEvent.change(within(drawer).getByLabelText("Status"), { target: { value: "Applied" } });
    await waitFor(() => {
      expect(updateTrackerCard).toHaveBeenCalledWith("card-1", { status: "Applied" });
    });
    await waitFor(() => {
      expect(container.querySelector('[aria-label="Applied column"]')).toHaveTextContent("Backend Intern");
    });
  });

  it("rolls an optimistic move back and reports a failed save", async () => {
    vi.mocked(updateTrackerCard).mockRejectedValue(new Error("Connection failed"));
    const { container } = render(<TrackerPage />);
    await screen.findByText("Backend Intern");
    openCard();
    fireEvent.change(screen.getByLabelText("Status"), { target: { value: "Applied" } });

    expect(await screen.findByRole("alert")).toHaveTextContent("Connection failed");
    expect(container.querySelector('[aria-label="Saved column"]')).toHaveTextContent("Backend Intern");
    expect(container.querySelector('[aria-label="Applied column"]')).not.toHaveTextContent("Backend Intern");
  });

  it("moves a card by dragging it onto another column", async () => {
    vi.mocked(updateTrackerCard).mockResolvedValue({ ...card, status: "Applied", allowed_transitions: config.transitions.Applied });
    const { container } = render(<TrackerPage />);
    const article = (await screen.findByText("Backend Intern")).closest("article") as HTMLElement;
    const data: Record<string, string> = {};
    const dataTransfer = { setData: (k: string, v: string) => { data[k] = v; }, getData: (k: string) => data[k] ?? "", effectAllowed: "" };
    fireEvent.dragStart(article, { dataTransfer });
    fireEvent.drop(container.querySelector('[aria-label="Applied column"]') as HTMLElement, { dataTransfer });
    await waitFor(() => expect(updateTrackerCard).toHaveBeenCalledWith("card-1", { status: "Applied" }));
  });

  it("adds an application from the + Add form", async () => {
    vi.mocked(createTrackerCard).mockResolvedValue({
      ...card, id: "card-2", title: "Data Intern", company: "Beta", location: "Pune", notes: null, deadline: null, url: null,
    });
    render(<TrackerPage />);
    await screen.findByText("Backend Intern");
    fireEvent.click(screen.getByRole("button", { name: "+ Add" }));
    fireEvent.change(screen.getByLabelText("Job title"), { target: { value: "Data Intern" } });
    fireEvent.change(screen.getByLabelText("Company"), { target: { value: "Beta" } });
    fireEvent.change(screen.getByLabelText("Location"), { target: { value: "Pune" } });
    fireEvent.click(screen.getByRole("button", { name: "Add" }));
    await waitFor(() => expect(createTrackerCard).toHaveBeenCalled());
    expect(vi.mocked(createTrackerCard).mock.calls[0][0]).toMatchObject({ title: "Data Intern", company: "Beta", location: "Pune", status: "Saved" });
    expect(await screen.findByText("Data Intern")).toBeInTheDocument();
  });

  it("shows a saved note as plain text without citation ids or review labels", async () => {
    vi.mocked(listTrackerCards).mockResolvedValue([{
      ...card,
      fit_note_claims: [{ text: "Built REST APIs with FastAPI.", source_chunk_ids: ["chunk-9"], requirement: "Python" }],
    }]);
    render(<TrackerPage />);
    await screen.findByText("Backend Intern");
    openCard();
    expect(screen.getByText("Built REST APIs with FastAPI.")).toBeInTheDocument();
    expect(screen.queryByText(/chunk-9/)).toBeNull();
    expect(screen.queryByText(/reviewed/i)).toBeNull();
  });
});
