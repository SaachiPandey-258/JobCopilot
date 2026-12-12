import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import ResumesPage from "./page";
import * as api from "@/lib/api";

const router = vi.hoisted(() => ({ push: () => undefined, replace: () => undefined }));
vi.mock("next/navigation", () => ({ useRouter: () => router }));

const resume = (over: Partial<api.Resume> = {}): api.Resume => ({
  id: "r1",
  label: "Backend Resume",
  parsed: {
    summary: "",
    education: [],
    skills: ["Python", "FastAPI"],
    experience: [],
    projects: [],
    links: [],
    entries: [
      { kind: "experience", title: "Backend Intern, Acme", dates: "May 2026 - Jul 2026", bullets: ["Built REST APIs.", "Added CI."] },
      { kind: "experience", title: "Data Intern, Beta", dates: "2025", bullets: ["Cleaned data."] },
      { kind: "project", title: "URL Shortener", dates: "", bullets: ["Used Redis."] },
      { kind: "education", title: "B.Tech Computer Engineering", dates: "2023 - 2027", bullets: [] },
    ],
  },
  status: "ready",
  is_default: true,
  parse_method: "rules",
  created_at: "2026-12-12T00:00:00Z",
  evidence_items: [],
  ...over,
});

vi.mock("@/lib/api", async importOriginal => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return {
    ...actual,
    getMe: vi.fn().mockResolvedValue({ id: "u1" }),
    listResumes: vi.fn(),
    saveResume: vi.fn(),
    makeDefaultResume: vi.fn(),
    uploadResume: vi.fn(),
    deleteResume: vi.fn(),
  };
});

describe("ResumesPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(api.listResumes).mockResolvedValue([resume(), resume({ id: "r2", label: "Product Resume", is_default: false })]);
  });

  it("shows skills as chips and one card per entry, with no review step or role mapping", async () => {
    render(<ResumesPage />);
    expect(await screen.findByText("Python")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Remove Python" })).toBeInTheDocument();
    expect(screen.getAllByRole("article")).toHaveLength(4);
    expect(screen.getByText("Backend Intern, Acme")).toBeInTheDocument();
    expect(screen.getByText("Data Intern, Beta")).toBeInTheDocument();
    expect(screen.getByText("Built REST APIs.")).toBeInTheDocument();
    expect(screen.queryByText(/review/i)).toBeNull();
    expect(screen.queryByText(/role/i)).toBeNull();
    expect(screen.queryByText(/mapping/i)).toBeNull();
    expect(screen.getByText("Default resume")).toBeInTheDocument();
  });

  it("removes a skill chip and saves immediately", async () => {
    vi.mocked(api.saveResume).mockResolvedValue(resume({ parsed: { ...resume().parsed, skills: ["FastAPI"] } }));
    render(<ResumesPage />);
    fireEvent.click(await screen.findByRole("button", { name: "Remove Python" }));
    await waitFor(() => expect(api.saveResume).toHaveBeenCalled());
    const payload = vi.mocked(api.saveResume).mock.calls[0][1];
    expect(payload.parsed.skills).toEqual(["FastAPI"]);
    expect(await screen.findByText("Saved.")).toBeInTheDocument();
  });

  it("edits one card without touching the others", async () => {
    vi.mocked(api.saveResume).mockImplementation(async (_id, body) => resume({ parsed: body.parsed }));
    render(<ResumesPage />);
    await screen.findByText("Data Intern, Beta");
    fireEvent.click(screen.getAllByRole("button", { name: "Edit" })[1]);
    fireEvent.change(screen.getByLabelText("Details, one per line"), { target: { value: "Cleaned survey data.\nBuilt a dashboard." } });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(api.saveResume).toHaveBeenCalled());
    const entries = vi.mocked(api.saveResume).mock.calls[0][1].parsed.entries!;
    expect(entries[0].bullets).toEqual(["Built REST APIs.", "Added CI."]);
    expect(entries[1].bullets).toEqual(["Cleaned survey data.", "Built a dashboard."]);
  });

  it("lets the user pick another resume as the default", async () => {
    vi.mocked(api.makeDefaultResume).mockResolvedValue(resume({ id: "r2", is_default: true }));
    render(<ResumesPage />);
    fireEvent.click(await screen.findByRole("button", { name: /Product Resume/ }));
    fireEvent.click(await screen.findByRole("button", { name: "Make default" }));
    await waitFor(() => expect(api.makeDefaultResume).toHaveBeenCalledWith("r2"));
    expect(await screen.findByText("Default resume")).toBeInTheDocument();
  });

  it("asks for a file before uploading and shows a friendly empty state", async () => {
    vi.mocked(api.listResumes).mockResolvedValue([]);
    render(<ResumesPage />);
    expect(await screen.findByText(/No resume yet/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Upload" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Choose a PDF or DOCX file first.");
  });
});
