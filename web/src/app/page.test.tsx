import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import HomePage from "./page";

describe("HomePage", () => {
  it("renders the JobCopilot heading and human-in-the-loop badge", () => {
    render(<HomePage />);
    expect(screen.getByRole("heading", { name: /jobcopilot/i })).toBeInTheDocument();
    expect(screen.getByText(/human-in-the-loop/i)).toBeInTheDocument();
  });
});
