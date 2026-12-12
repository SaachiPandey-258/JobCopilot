import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import LoginPage from "./page";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
  useSearchParams: () => new URLSearchParams("error=account_exists_password"),
}));

describe("LoginPage", () => {
  it("renders Google and email/password sign-in and shows account-exists alert", () => {
    render(<LoginPage />);
    expect(screen.getByRole("heading", { name: /sign in to jobcopilot/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /continue with google/i })).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent(/already exists using email and password/i);
  });
});
