import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { MemoryRouter, Routes, Route, useLocation } from "react-router-dom";
import { AdminLayout } from "./AdminLayout";
import type { Proposal } from "./adminAgentState";
vi.mock('../../shared/api/client', async importOriginal => ({
  ...await importOriginal<typeof import('../../shared/api/client')>(),
  excludeAdminTraffic: vi.fn(async () => {}),
}));
const candidate = (revision = 2, title = "First draft"): Proposal => ({
  id: "proposal-1",
  conversation_id: "conversation-123456789",
  revision,
  status: "pending",
  digest: String(revision).repeat(64),
  expires_at: 9999999999,
  operations: [
    {
      resource: "project",
      target: "alpha",
      before: { title: "Original" },
      after: {
        id: "alpha",
        title,
        summary: "Draft summary",
        year: "2024",
        context: "Academic",
        project_type: "Academic project",
        technologies: ["Python"],
        body_html: "<h2>Work</h2><p>Draft article</p>",
        status: "published",
        archive: false,
      },
    },
  ],
});
const response = (data: unknown, status = 200) => ({
  ok: status < 400,
  status,
  json: async () => data,
});
function Page() {
  const location = useLocation();
  return <div data-testid="page-path">{location.pathname}</div>;
}
function mount() {
  return render(
    <MemoryRouter initialEntries={["/admin/projects"]}>
      <Routes>
        <Route path="/admin" element={<AdminLayout />}>
          <Route path="*" element={<Page />} />
        </Route>
      </Routes>
    </MemoryRouter>,
  );
}
async function send(user: ReturnType<typeof userEvent.setup>, text: string) {
  await user.type(
    screen.getByRole("textbox", { name: "Message Admin Agent" }),
    text,
  );
  await user.click(screen.getByRole("button", { name: "Send message" }));
}
beforeEach(() => {
  sessionStorage.clear();
  vi.restoreAllMocks();
});

describe("Admin draft conversation", () => {
  it("opens by default, minimizes to one launcher and preserves text on navigation", async () => {
    const user = userEvent.setup();
    mount();
    expect(
      screen.getByRole("region", { name: "Admin Agent conversation" }),
    ).toBeVisible();
    expect(
      screen.queryByRole("link", { name: "Admin AI Agent" }),
    ).not.toBeInTheDocument();
    await user.type(
      screen.getByRole("textbox", { name: "Message Admin Agent" }),
      "Unsent message",
    );
    await user.click(
      screen.getByRole("button", { name: "Minimize Admin Agent" }),
    );
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
    await user.click(screen.getByRole("link", { name: "Account Profile" }));
    await user.click(screen.getByRole("button", { name: "Admin Agent" }));
    expect(
      screen.getByRole("textbox", { name: "Message Admin Agent" }),
    ).toHaveValue("Unsent message");
  });
  it("refines the open wizard twice and approves only the last displayed revision", async () => {
    const first = candidate(),
      second = candidate(3, "Second draft"),
      final = candidate(4, "Final draft");
    const fetcher = vi
      .fn()
      .mockResolvedValueOnce(
        response({ answer: "Prepared first", proposal: first }),
      )
      .mockResolvedValueOnce(
        response({ answer: "Refined second", proposal: second }),
      )
      .mockResolvedValueOnce(
        response({ answer: "Refined final", proposal: final }),
      )
      .mockResolvedValueOnce(
        response({
          ...final,
          status: "applied",
          result: { changed: [{ resource: "project", target: "alpha" }] },
        }),
      );
    vi.stubGlobal("fetch", fetcher);
    const changed = vi.fn();
    window.addEventListener("portfolio:projects-updated", changed);
    const user = userEvent.setup();
    mount();
    await send(user, "Change title");
    await screen.findByRole("heading", { name: "First draft" });
    expect(fetcher).toHaveBeenCalledTimes(1);
    await send(user, "Change it again");
    await screen.findByRole("heading", { name: "Second draft" });
    expect(JSON.parse(fetcher.mock.calls[1][1].body)).toMatchObject({
      proposal_id: first.id,
      revision: 2,
    });
    await send(user, "One final revision");
    await screen.findByRole("heading", { name: "Final draft" });
    await user.click(screen.getByRole("button", { name: "Approve changes" }));
    await screen.findByRole("heading", { name: "Changes saved" });
    expect(fetcher.mock.calls[3][0]).toBe(
      "/api/admin/agent/proposals/proposal-1/approve",
    );
    expect(JSON.parse(fetcher.mock.calls[3][1].body)).toMatchObject({
      revision: 4,
      digest: final.digest,
    });
    expect(changed).toHaveBeenCalledOnce();
    window.removeEventListener("portfolio:projects-updated", changed);
  });
  it("close keeps the draft; reopen and reject never calls approve", async () => {
    const p = candidate();
    const fetcher = vi
      .fn()
      .mockResolvedValueOnce(response({ answer: "Prepared", proposal: p }))
      .mockResolvedValueOnce(response({ ...p, status: "rejected" }));
    vi.stubGlobal("fetch", fetcher);
    const user = userEvent.setup();
    mount();
    await send(user, "Prepare title");
    await screen.findByRole("heading", { name: "First draft" });
    await user.click(
      screen.getByRole("button", { name: "Close review", exact: true }),
    );
    await user.click(
      await screen.findByRole("button", { name: "Review draft · revision 2" }),
    );
    await user.click(
      screen.getByRole("button", { name: "Reject", exact: true }),
    );
    await screen.findByRole("heading", { name: "Draft rejected" });
    expect(
      fetcher.mock.calls.filter((c) => String(c[0]).endsWith("/approve")),
    ).toHaveLength(0);
  });
  it("keeps a dismissed terminal draft closed after an invalid new upload request", async () => {
    const p = candidate();
    const rejected = { ...p, status: "rejected" };
    const fetcher = vi.fn()
      .mockResolvedValueOnce(response({answer: "Prepared", proposal: p}))
      .mockResolvedValueOnce(response(rejected))
      .mockResolvedValueOnce(response({detail: "Attachment could not be read."}, 400))
      .mockResolvedValueOnce(response(rejected));
    vi.stubGlobal("fetch", fetcher);
    const user = userEvent.setup();
    mount();
    await send(user, "Prepare draft");
    await screen.findByRole("dialog");
    await user.click(screen.getByRole("button", {name: "Reject", exact: true}));
    await screen.findByRole("heading", {name: "Draft rejected"});
    await user.click(screen.getByRole("button", {name: "Done", exact: true}));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    await send(user, "Read unsupported attachment");
    await screen.findByText("Attachment could not be read.");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(screen.getByRole("textbox", {name: "Message Admin Agent"})).toHaveValue("Read unsupported attachment");
  });
  it("opens Agent Observability in a new tab, like System Monitoring", () => {
    mount();
    for (const [name, href] of [["System Monitoring", "/admin/monitoring"], ["Agent Observability", "/admin/observability"]]) {
      const link = screen.getByRole("link", { name });
      expect(link).toHaveAttribute("href", href);
      expect(link).toHaveAttribute("target", "_blank");
      expect(link).toHaveAttribute("rel", "noopener noreferrer");
    }
    expect(screen.getByRole("link", { name: "Projects" })).not.toHaveAttribute("target");
  });
  it("lets the agent navigate to Agent Observability", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValueOnce(
        response({ answer: "Opening Agent Observability", proposal: { ...candidate(), operations: [] }, navigate_to: "/admin/observability" }),
      ),
    );
    const user = userEvent.setup();
    mount();
    await send(user, "Show me the agent token usage");
    await screen.findByText("Opening Agent Observability");
    await waitFor(() =>
      expect(screen.getByTestId("page-path")).toHaveTextContent("/admin/observability"),
    );
  });
  it("keeps chat in the review and allows navigation to profile without losing the draft", async () => {
    const p = candidate();
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValueOnce(response({ answer: "Prepared", proposal: p }))
        .mockResolvedValueOnce(
          response({
            answer: "Profile opened",
            proposal: { ...p, revision: 3 },
            navigate_to: "/admin/profile",
          }),
        ),
    );
    const user = userEvent.setup();
    mount();
    await send(user, "Draft");
    await screen.findByRole("dialog");
    await send(user, "Navigate to profile");
    await screen.findByText("Profile opened");
    // The reply can render before React Router commits its navigation transition.
    await waitFor(() =>
      expect(screen.getByTestId("page-path")).toHaveTextContent("/admin/profile"),
    );
    expect(screen.getByRole("dialog")).toHaveTextContent("Revision 3 · pending");
    expect(
      within(screen.getByRole("dialog")).getByRole("textbox", {
        name: "Message Admin Agent",
      }),
    ).toBeVisible();
  });
  it("disables approve while chat is preparing a revision and preserves prior draft on failure", async () => {
    const p = candidate();
    let finish: (value: any) => void = () => {};
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValueOnce(response({ answer: "Prepared", proposal: p }))
        .mockImplementationOnce(
          () =>
            new Promise((r) => {
              finish = r;
            }),
        ),
    );
    const user = userEvent.setup();
    mount();
    await send(user, "Draft");
    await screen.findByRole("dialog");
    await send(user, "Revise");
    expect(
      screen.getByRole("button", { name: "Approve changes" }),
    ).toBeDisabled();
    finish(
      response(
        {
          detail: {
            message: "Provider unavailable",
            trace_id: "server-reference",
            proposal: { ...p, revision: 3 },
          },
        },
        503,
      ),
    );
    await screen.findByText(/Provider unavailable/);
    expect(screen.getByRole("heading", { name: "First draft" })).toBeVisible();
    await waitFor(() =>
      expect(
        screen.getByRole("button", { name: "Approve changes" }),
      ).toBeEnabled(),
    );
  });
  it("recovers pending draft and transcript after remount", async () => {
    const p = {
      ...candidate(),
      messages: [
        { role: "user", text: "Earlier request" },
        { role: "assistant", text: "Earlier draft" },
      ],
    };
    sessionStorage.setItem(
      "portfolio-admin-workspace",
      JSON.stringify({ id: p.id }),
    );
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(response(p)));
    mount();
    await screen.findByRole("heading", { name: "First draft" });
    await waitFor(() =>
      expect(screen.getByText("Earlier request")).toBeVisible(),
    );
  });
  it("sends attachment with conversation and draft context", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValue(
          response({ answer: "File reviewed", proposal: candidate() }),
        ),
    );
    const user = userEvent.setup();
    const { container } = mount();
    await user.upload(
      container.querySelector('input[type="file"]')!,
      new File(["source"], "case.txt", { type: "text/plain" }),
    );
    await send(user, "Use the attached facts");
    await screen.findByRole("dialog");
    const [url, options] = (fetch as any).mock.calls[0];
    expect(url).toBe("/api/admin/agent/chat-upload");
    expect(options.body.get("file").name).toBe("case.txt");
    expect(JSON.parse(options.body.get("payload"))).toMatchObject({
      command: "Use the attached facts",
      page: "/admin/projects",
    });
  });
  it("field edits require applying the new draft before approval", async () => {
    const p = candidate();
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValueOnce(response({ answer: "Prepared", proposal: p }))
        .mockResolvedValueOnce(response(candidate(3, "Edited title"))),
    );
    const user = userEvent.setup();
    mount();
    await send(user, "Draft");
    await screen.findByRole("dialog");
    await user.click(screen.getByRole("button", { name: "Edit draft fields" }));
    expect(
      screen.getByRole("button", { name: "Approve changes" }),
    ).toBeDisabled();
    expect(screen.queryByText("Preparing your request…")).not.toBeInTheDocument();
    const input = screen.getByRole("textbox", { name: "Draft title" });
    await user.clear(input);
    await user.type(input, "Edited title");
    await user.click(screen.getByRole("button", { name: "Update draft" }));
    await screen.findByRole("heading", { name: "Edited title" });
    expect((fetch as any).mock.calls[1][1].method).toBe("PATCH");
  });
});


it("moves an image to the transcript and clears the composer while upload is pending; releases its preview", async () => {
  const create = vi.fn(() => "blob:thumbnail-preview");
  const revoke = vi.fn();
  Object.defineProperty(URL, "createObjectURL", {configurable: true, value: create});
  Object.defineProperty(URL, "revokeObjectURL", {configurable: true, value: revoke});
  let finish: (value: any) => void = () => {};
  const fetcher = vi.fn().mockImplementation(() => new Promise(r => {finish = r;}));
  vi.stubGlobal("fetch", fetcher);
  const user = userEvent.setup();
  const view = mount();
  const file = new File(["synthetic"], "thumbnail.png", {type: "image/png"});
  await user.upload(view.container.querySelector('input[type="file"]')!, file);
  await user.type(screen.getByRole("textbox", {name: "Message Admin Agent"}), "Use as thumbnail{Enter}");
  expect(screen.getByRole("textbox", {name: "Message Admin Agent"})).toHaveValue("");
  expect(screen.queryByRole("button", {name: "Remove attachment"})).not.toBeInTheDocument();
  const transcript = screen.getByRole("log");
  expect(within(transcript).getByLabelText("Attached file: thumbnail.png")).toBeVisible();
  expect(within(transcript).getByRole("img", {name: "thumbnail.png"})).toHaveAttribute("src", "blob:thumbnail-preview");
  expect(fetcher.mock.calls[0][1].body.get("file")).toBe(file);
  await user.keyboard("{Enter}");
  expect(fetcher).toHaveBeenCalledOnce();
  finish(response({answer: "Thumbnail ready", proposal: candidate()}));
  await screen.findByRole("dialog");
  await waitFor(() => expect(screen.getByLabelText("Attached file: thumbnail.png")).toBeVisible());
  view.unmount();
  expect(revoke).toHaveBeenCalledWith("blob:thumbnail-preview");
});

it("restores the file and command for retry after a failed upload", async () => {
  const p = candidate();
  const fetcher = vi.fn().mockResolvedValue(response({detail: {message: "Provider unavailable", proposal: p}}, 503));
  vi.stubGlobal("fetch", fetcher);
  const user = userEvent.setup();
  const {container} = mount();
  const file = new File(["synthetic"], "article.pdf", {type: "application/pdf"});
  await user.upload(container.querySelector('input[type="file"]')!, file);
  await send(user, "Read this document");
  await screen.findByText(/Provider unavailable/);
  expect(screen.getByRole("textbox", {name: "Message Admin Agent"})).toHaveValue("Read this document");
  expect(screen.getByRole("button", {name: "Remove attachment"})).toBeVisible();
  expect(within(screen.getByRole("log")).getByLabelText("Attached file: article.pdf")).toBeVisible();
});

it("recovers the persisted attachment card and private image preview after reload", async () => {
  const p = {...candidate(), messages: [{role: "user", text: "Set thumbnail", attachment: {name: "photo.jpg", type: "image/jpeg", preview_url: "/api/admin/agent/proposals/proposal-1/images/abc"}}, {role: "assistant", text: "Review the image"}]};
  sessionStorage.setItem("portfolio-admin-workspace", JSON.stringify({id: p.id}));
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(response(p)));
  mount();
  expect(await screen.findByRole("img", {name: "photo.jpg"})).toHaveAttribute("src", "/api/admin/agent/proposals/proposal-1/images/abc");
});
