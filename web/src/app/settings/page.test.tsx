import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import SettingsPage from "./page";
import * as api from "@/lib/api";

const router = vi.hoisted(() => ({ push: () => undefined, replace: () => undefined }));
vi.mock("next/navigation", () => ({ useRouter: () => router }));
vi.mock("@/lib/api", async importOriginal => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return {
    ...actual,
    getMe: vi.fn().mockResolvedValue({ id: "u1" }),
    getOnboardingMetadata: vi.fn().mockResolvedValue({ skills: [], roles: [], locations: [] }),
    getPreferences: vi.fn().mockResolvedValue({
      skills: [], roles: [], locations: [], open_to_remote: true, open_to_relocate: false,
      min_stipend_inr_month: 0, include_undisclosed_stipend: true, graduation_year: null,
    }),
    exportMyData: vi.fn().mockResolvedValue({ account: { email: "a@b.c" } }),
    deleteMyAccount: vi.fn().mockResolvedValue(undefined),
  };
});

describe("Settings data controls", () => {
  it("offers a download and links to the privacy note", async () => {
    URL.createObjectURL = vi.fn(() => "blob:x");
    URL.revokeObjectURL = vi.fn();
    render(<SettingsPage />);
    fireEvent.click(await screen.findByRole("button", { name: "Download my data" }));
    await waitFor(() => expect(api.exportMyData).toHaveBeenCalled());
    expect(screen.getByRole("link", { name: "privacy note" })).toHaveAttribute("href", "/privacy");
  });

  it("only deletes after the user types DELETE", async () => {
    Object.defineProperty(window, "location", { value: { assign: vi.fn() }, writable: true });
    render(<SettingsPage />);
    fireEvent.click(await screen.findByRole("button", { name: "Delete my account" }));
    const confirm = screen.getByRole("button", { name: "Delete everything" });
    expect(confirm).toBeDisabled();
    fireEvent.change(screen.getByLabelText(/Type DELETE/), { target: { value: "DELETE" } });
    expect(confirm).toBeEnabled();
    fireEvent.click(confirm);
    await waitFor(() => expect(api.deleteMyAccount).toHaveBeenCalled());
    expect(window.location.assign).toHaveBeenCalledWith("/");
  });
});
