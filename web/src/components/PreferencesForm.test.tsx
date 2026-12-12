import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { PreferencesForm } from "./PreferencesForm";

const metadata = {
  skills: [
    { name: "JavaScript", aliases: ["js"] },
    { name: "Python", aliases: ["py"] },
  ],
  roles: ["Backend", "Full-Stack"],
  locations: ["Mumbai", "Bengaluru"],
};

const initial = {
  skills: [],
  roles: [],
  locations: [],
  open_to_remote: true,
  open_to_relocate: false,
  min_stipend_inr_month: 15000,
  include_undisclosed_stipend: true,
  graduation_year: 2027,
};

describe("PreferencesForm", () => {
  it("searches skills by alias and submits selected preferences", async () => {
    const onSubmit = vi.fn().mockResolvedValue(undefined);
    render(
      <PreferencesForm
        metadata={metadata}
        initial={initial}
        submitLabel="Save & continue"
        onSubmit={onSubmit}
      />,
    );

    const search = screen.getByLabelText(/search skills/i);
    fireEvent.change(search, { target: { value: "js" } });
    fireEvent.click(screen.getByRole("button", { name: /\+ JavaScript/i }));
    fireEvent.click(screen.getByRole("button", { name: "Backend" }));
    fireEvent.click(screen.getByRole("button", { name: "Mumbai" }));
    fireEvent.click(screen.getByRole("button", { name: /save & continue/i }));

    expect(onSubmit).toHaveBeenCalledWith({
      skills: ["JavaScript"],
      roles: ["Backend"],
      locations: ["Mumbai"],
      open_to_remote: true,
      open_to_relocate: false,
      min_stipend_inr_month: 15000,
      include_undisclosed_stipend: true,
      graduation_year: 2027,
    });
  });
});
