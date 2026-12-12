import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import HomePage from "./page";

describe("HomePage", () => {
  it("renders the JobCopilot heading and no developer badge", () => {
    render(<HomePage />);
    expect(screen.getByRole("heading", { name: /jobcopilot/i })).toBeInTheDocument();
    expect(screen.queryByText(/human-in-the-loop/i)).toBeNull();
  });
});
