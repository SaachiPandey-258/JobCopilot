import { afterEach, describe, expect, it, vi } from "vitest";
import { signup } from "./api";
afterEach(() => vi.unstubAllGlobals());
describe("signup validation responses", () => {
  it("turns FastAPI validation details into readable field messages", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify({
      detail: [{ loc: ["body", "email"], msg: "value is not a valid email address", type: "value_error" }],
    }), { status: 422 })));
    await expect(signup({ name: "Demo", email: "invalid", password: "example-password" }))
      .rejects.toThrow("email: value is not a valid email address");
  });
  it("falls back for unknown structured error details", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify({ detail: { unexpected: true } }), { status: 400 })));
    await expect(signup({ name: "Demo", email: "invalid", password: "example-password" })).rejects.toThrow("Request failed (400)");
  });
});
