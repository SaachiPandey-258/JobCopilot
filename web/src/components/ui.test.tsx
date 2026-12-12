import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { ErrorState } from "./ui";

it("Retry resubmits a form only once", () => {
  const submit = vi.fn();
  render(<form onSubmit={event => { event.preventDefault(); submit(); }}>
    <ErrorState message="Try again" onRetry={() => document.querySelector("form")?.requestSubmit()} />
  </form>);
  fireEvent.click(screen.getByRole("button", { name: "Retry" }));
  expect(submit).toHaveBeenCalledTimes(1);
});
