import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AdminResourcePage } from "./AdminDashboard";

const original = window.location;
afterEach(() => {
  Object.defineProperty(window, "location", { value: original, configurable: true });
  vi.unstubAllGlobals();
});

function stubLocation() {
  const replace = vi.fn();
  Object.defineProperty(window, "location", { value: { ...original, replace }, configurable: true });
  return replace;
}

describe("Admin external resources", () => {
  it("opens the configured Langfuse project for Agent Observability", async () => {
    const replace = stubLocation();
    const fetcher = vi.fn(async () => ({
      ok: true,
      json: async () => ({ langfuse_url: "https://cloud.langfuse.com/project/portfolio" }),
    }));
    vi.stubGlobal("fetch", fetcher);
    render(<AdminResourcePage kind="observability" />);
    expect(screen.getByRole("heading", { name: "Agent Observability" })).toBeVisible();
    await waitFor(() => expect(replace).toHaveBeenCalledWith("https://cloud.langfuse.com/project/portfolio"));
    expect(fetcher).toHaveBeenCalledWith("/api/admin/observability");
  });

  it("explains a missing Langfuse destination instead of redirecting", async () => {
    const replace = stubLocation();
    vi.stubGlobal("fetch", vi.fn(async () => ({ ok: true, json: async () => ({ langfuse_url: "" }) })));
    render(<AdminResourcePage kind="observability" />);
    expect(await screen.findByText("This admin resource has no configured destination")).toBeVisible();
    expect(replace).not.toHaveBeenCalled();
  });
});
