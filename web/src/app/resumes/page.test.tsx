import { render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import ResumesPage from "./page";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
}));

vi.mock("@/lib/api", () => ({
  ApiError: class extends Error {},
  getMe: vi.fn().mockResolvedValue({
    id: "u1",
    email: "saachi@example.com",
    name: "Saachi",
    has_password: true,
    has_google: false,
    onboarding_completed: true,
    created_at: "2026-12-12T00:00:00Z",
  }),
  listResumes: vi.fn().mockResolvedValue([
    {
      id: "r1",
      label: "Backend Resume",
      parsed: {
        summary: "Backend dev",
        education: ["B.Tech CE"],
        skills: ["Python", "FastAPI"],
        experience: ["Intern at Acme"],
        projects: ["URL Shortener"],
        links: [],
      },
      status: "pending_review",
      parse_method: "rules",
      created_at: "2026-12-12T00:00:00Z",
      evidence_items: [],
    },
  ]),
  getPreferences: vi.fn().mockResolvedValue({
    skills: ["Python"],
    roles: ["Backend"],
    locations: ["Mumbai"],
    open_to_remote: true,
    open_to_relocate: false,
    min_stipend_inr_month: 15000,
    include_undisclosed_stipend: true,
    graduation_year: 2027,
  }),
  getRoleMapping: vi.fn().mockResolvedValue({
    default_resume_id: "r1",
    mappings: [],
  }),
}));

describe("ResumesPage", () => {
  it("renders upload privacy notice, review editor, and role mapping", async () => {
    render(<ResumesPage />);
    await waitFor(() => {
      expect(screen.getByText(/discarded immediately after parsing/i)).toBeInTheDocument();
    });
    expect(screen.getByRole("button", { name: /save review & generate evidence/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /save role mapping/i })).toBeInTheDocument();
  });
});
